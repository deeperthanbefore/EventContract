"""
Price Storage Module

价格存储和发布模块，负责：
- 存储价格到 Redis（TTL 10 秒）
- 发布消息到 market_update:{symbol}
- 异步存储混合价格到 PostgreSQL price_snapshots
- 实现重试机制（指数退避，最多 3 次）

需求：6.1-6.8, 12.1-12.5
"""

import asyncio
import logging
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional, Any
from urllib.parse import quote, urlsplit, urlunsplit
import msgspec

import redis.asyncio as redis
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy import text

from config import settings

logger = logging.getLogger("PriceEngine.Storage")
logger.info("PriceStorage JSON backend selected: msgspec")


def _json_loads(payload: str | bytes) -> Any:
    return msgspec.json.decode(payload)


def _json_dumps(payload: Any) -> str:
    return msgspec.json.encode(payload).decode("utf-8")


def mask_database_url(db_url: str) -> str:
    """隐藏数据库 URL 中的密码，避免泄露敏感信息。"""
    try:
        parsed = urlsplit(db_url)
        if not parsed.scheme or not parsed.netloc:
            return "<invalid-db-url>"

        host = parsed.hostname or ""
        port = f":{parsed.port}" if parsed.port else ""

        if parsed.username:
            username = quote(parsed.username)
            userinfo = f"{username}:***@"
        else:
            userinfo = ""

        safe_netloc = f"{userinfo}{host}{port}"
        return urlunsplit((parsed.scheme, safe_netloc, parsed.path, parsed.query, ""))
    except Exception:
        return "<db-url-masked>"


@dataclass
class PriceData:
    """
    价格数据类
    
    用于封装价格存储所需的所有数据。
    """
    symbol: str  # 平台符号（如 BTC/TAKER、BTCUSDT、XAUUSD）
    price: Decimal  # 混合价格
    real_price: Decimal  # 真实价格
    timestamp: datetime  # 时间戳
    is_mixed: bool  # 是否为混合价格
    source_type: str = "binance"  # 数据源类型标识（如 binance、tiingo）

    def to_redis_dict(self) -> dict:
        """转换为 Redis 存储格式。"""
        return {
            "symbol": self.symbol,
            "price": str(self.price),
            "real_price": str(self.real_price),
            "timestamp": self.timestamp.isoformat(),
            "is_mixed": self.is_mixed,
            "source_type": self.source_type
        }

    def to_json(self) -> str:
        """转换为 JSON 字符串。"""
        return _json_dumps(self.to_redis_dict())


class PriceStorage:
    """
    价格存储类
    
    负责将价格数据存储到 Redis 和 PostgreSQL，并发布更新通知。
    
    需求：6.1-6.8, 12.1-12.5
    """

    def __init__(self):
        """初始化价格存储器。"""
        self._redis_client: Optional[redis.Redis] = None
        self._db_engine: Optional[AsyncEngine] = None
        self._session_factory: Optional[async_sessionmaker] = None
        self._redis_connected: bool = False
        self._db_connected = False
        self._owns_db_engine: bool = False
        # 缓存交易对精度，避免高频数据库查询
        self._symbol_precisions: dict[str, int] = {}

        # 配置
        self._price_cache_ttl: int = settings.PRICE_CACHE_TTL  # Redis TTL（秒）
        self._max_retries: int = settings.DB_INSERT_MAX_RETRIES  # 最大重试次数
        self._retry_delay: int = settings.DB_INSERT_RETRY_DELAY  # 重试延迟（秒）
        self._redis_circuit_breaker_threshold: int = settings.REDIS_CIRCUIT_BREAKER_THRESHOLD
        self._redis_circuit_breaker_cooldown: int = settings.REDIS_CIRCUIT_BREAKER_COOLDOWN
        self._redis_error_log_window_seconds: int = settings.REDIS_ERROR_LOG_WINDOW_SECONDS
        self._redis_warn_log_window_seconds: int = settings.REDIS_WARN_LOG_WINDOW_SECONDS

        # Redis 熔断器状态
        self._redis_failure_streak: int = 0
        self._redis_circuit_opened_at: Optional[float] = None

        # 日志限频状态：key -> (window_start, suppressed_count)
        self._throttled_log_state: dict[str, tuple[float, int]] = {}

    async def connect_redis(self) -> bool:
        """
        连接 Redis。
        
        Returns:
            是否连接成功
        """
        try:
            self._redis_client = redis.from_url(
                settings.REDIS_URL,
                encoding="utf-8",
                decode_responses=True,
                socket_connect_timeout=settings.REDIS_CONNECTION_TIMEOUT,
                socket_timeout=settings.REDIS_OPERATION_TIMEOUT,
                max_connections=settings.REDIS_MAX_CONNECTIONS,
                health_check_interval=settings.REDIS_HEALTH_CHECK_INTERVAL,
                retry_on_timeout=settings.REDIS_RETRY_ON_TIMEOUT,
            )

            # 测试连接
            await self._redis_client.ping()
            self._redis_connected = True
            self._redis_failure_streak = 0
            self._redis_circuit_opened_at = None
            logger.info(f"Redis connected: {settings.REDIS_URL}")
            return True

        except (redis.ConnectionError, redis.TimeoutError) as e:
            logger.error(f"Redis connection failed: {e}")
            self._redis_connected = False
            self._redis_client = None
            return False
        except Exception as e:
            logger.error(f"Unexpected error connecting to Redis: {e}")
            self._redis_connected = False
            self._redis_client = None
            return False

    def _log_throttled(self, key: str, level: str, window_seconds: int, message: str) -> None:
        """按 key 对日志进行窗口限频，避免故障时日志风暴。"""
        now = time.monotonic()
        last_start, suppressed = self._throttled_log_state.get(key, (0.0, 0))

        if now - last_start >= window_seconds:
            if last_start > 0 and suppressed > 0:
                message = f"{message} | suppressed={suppressed}"
            self._throttled_log_state[key] = (now, 0)
            getattr(logger, level)(message)
            return

        self._throttled_log_state[key] = (last_start, suppressed + 1)

    def _is_redis_operation_allowed(self, operation: str, symbol: str) -> bool:
        """判断当前是否允许执行 Redis 操作（连接状态 + 熔断状态）。"""
        if not self._redis_connected or not self._redis_client:
            self._log_throttled(
                key=f"redis_warn:not_connected:{operation}",
                level="warning",
                window_seconds=self._redis_warn_log_window_seconds,
                message=f"Redis not connected, skipping {operation} for {symbol}",
            )
            return False

        if self._redis_circuit_opened_at is None:
            return True

        now = time.monotonic()
        elapsed = now - self._redis_circuit_opened_at
        if elapsed < self._redis_circuit_breaker_cooldown:
            cooldown_left = self._redis_circuit_breaker_cooldown - elapsed
            self._log_throttled(
                key=f"redis_warn:circuit_open:{operation}",
                level="warning",
                window_seconds=self._redis_warn_log_window_seconds,
                message=(
                    f"Redis circuit breaker open, skipping {operation} for {symbol}, "
                    f"cooldown_left={cooldown_left:.2f}s"
                ),
            )
            return False

        logger.info("Redis circuit breaker cooldown ended, entering half-open state")
        return True

    def _record_redis_success(self) -> None:
        """记录 Redis 成功操作，重置熔断器状态。"""
        self._redis_failure_streak = 0
        if self._redis_circuit_opened_at is not None:
            logger.info("Redis circuit breaker closed after successful probe")
            self._redis_circuit_opened_at = None

    def _record_redis_failure(self, operation: str, symbol: str, error: Exception) -> None:
        """记录 Redis 失败操作，并根据连续失败次数触发熔断。"""
        self._redis_failure_streak += 1
        self._log_throttled(
            key=f"redis_error:{operation}",
            level="error",
            window_seconds=self._redis_error_log_window_seconds,
            message=(
                f"Redis {operation} failed for {symbol}: {error} "
                f"(failure_streak={self._redis_failure_streak})"
            ),
        )

        if (
            self._redis_failure_streak >= self._redis_circuit_breaker_threshold
            and self._redis_circuit_opened_at is None
        ):
            self._redis_circuit_opened_at = time.monotonic()
            logger.warning(
                "Redis circuit breaker opened after %s consecutive failures",
                self._redis_failure_streak,
            )

    async def connect_postgres(
        self,
        session_factory: Optional[async_sessionmaker] = None,
        db_engine: Optional[AsyncEngine] = None,
    ) -> bool:
        """
        连接 PostgreSQL。
        
        Returns:
            是否连接成功
        """
        try:
            if session_factory is not None:
                self._session_factory = session_factory
                self._db_engine = db_engine
                self._db_connected = True
                self._owns_db_engine = False
                logger.info(
                    "PostgreSQL connected via shared session factory: %s",
                    mask_database_url(settings.DATABASE_URL),
                )
                await self.preload_precisions()
                return True

            self._db_engine = create_async_engine(
                settings.DATABASE_URL,
                pool_size=settings.DB_POOL_SIZE,
                max_overflow=settings.DB_MAX_OVERFLOW,
                pool_pre_ping=True,
                echo=False,
            )

            self._session_factory = async_sessionmaker(
                self._db_engine,
                class_=AsyncSession,
                expire_on_commit=False
            )

            # 测试连接
            async with self._db_engine.connect() as conn:
                await conn.execute(text("SELECT 1"))

            self._db_connected = True
            self._owns_db_engine = True
            logger.info(
                "PostgreSQL connected: %s",
                mask_database_url(settings.DATABASE_URL),
            )

            # 预加载所有已有的精度信息
            await self.preload_precisions()

            return True

        except Exception as e:
            logger.error(f"PostgreSQL connection failed: {e}")
            self._db_connected = False
            self._owns_db_engine = False
            self._db_engine = None
            self._session_factory = None
            return False

    async def preload_precisions(self) -> None:
        """从数据库预加载所有交易对的精度信息。"""
        if not self._db_connected or not self._session_factory:
            return

        try:
            async with self._session_factory() as session:
                result = await session.execute(
                    text("SELECT symbol, decimal_precision FROM coin_info WHERE decimal_precision IS NOT NULL")
                )
                rows = result.fetchall()

                for symbol, decimal_precision in rows:
                    self._symbol_precisions[symbol] = int(decimal_precision)

                logger.info(f"Preloaded {len(self._symbol_precisions)} precisions from database")
        except Exception as e:
            logger.error(f"Failed to preload precisions: {e}")

    async def close(self) -> None:
        """关闭所有连接。"""
        if self._redis_client:
            try:
                await self._redis_client.close()
                logger.info("Redis connection closed")
            except Exception as e:
                logger.warning(f"Error closing Redis connection: {e}")
            finally:
                self._redis_client = None
                self._redis_connected = False

        if self._db_engine and self._owns_db_engine:
            try:
                await self._db_engine.dispose()
                logger.info("PostgreSQL connection closed")
            except Exception as e:
                logger.warning(f"Error closing PostgreSQL connection: {e}")
            finally:
                self._db_engine = None
                self._session_factory = None
                self._db_connected = False
                self._owns_db_engine = False
        elif self._db_connected:
            logger.info("PostgreSQL shared session factory released")
            self._db_engine = None
            self._session_factory = None
            self._db_connected = False
            self._owns_db_engine = False

    async def store_to_price_history(self, price_data: PriceData) -> bool:
        """
        存储价格到 Redis Sorted Set（价格历史）。
        
        使用 ZADD 将价格数据存储到 `price_history:{symbol}` 有序集合，
        使用毫秒级 Unix 时间戳作为 score。
        
        Args:
            price_data: 价格数据（使用平台符号）
        
        Returns:
            是否存储成功
        
        Redis 操作:
            ZADD price_history:{symbol} {timestamp_ms} {json_data}
        
        需求：1.1, 1.2, 1.3
        """
        if not self._is_redis_operation_allowed("store_to_price_history", price_data.symbol):
            return False

        try:
            key = f"price_history:{price_data.symbol}"

            # 需求：1.2 - 使用毫秒级 Unix 时间戳作为 score
            timestamp_ms = int(price_data.timestamp.timestamp() * 1000)

            # 需求：1.3 - 将价格数据序列化为 JSON 作为 member
            member = price_data.to_json()

            # 需求：1.1 - 使用 ZADD 存储到有序集合
            await self._redis_client.zadd(key, {member: timestamp_ms})
            self._record_redis_success()

            logger.debug(
                f"Stored price to history: {key}, "
                f"price={price_data.price}, score={timestamp_ms}"
            )
            return True

        except redis.RedisError as e:
            self._record_redis_failure("store_to_price_history", price_data.symbol, e)
            return False
        except Exception as e:
            logger.error(f"Unexpected error storing to price history: {e}")
            return False

    async def store_to_redis(self, price_data: PriceData) -> bool:
        """
        存储价格到 Redis。
        
        将价格数据存储到 Redis 键 "market_price:{symbol}"，设置 TTL。
        
        Args:
            price_data: 价格数据
        
        Returns:
            是否存储成功
        
        需求：6.1-6.3
        """
        if not self._is_redis_operation_allowed("store_to_redis", price_data.symbol):
            return False

        try:
            key = f"market_price:{price_data.symbol}"
            value = price_data.to_json()

            # 需求：6.3 - 设置过期时间为 10 秒
            await self._redis_client.set(key, value, ex=self._price_cache_ttl)
            self._record_redis_success()

            logger.debug(
                f"Stored price to Redis: {key}, "
                f"price={price_data.price}, TTL={self._price_cache_ttl}s"
            )
            return True

        except redis.RedisError as e:
            self._record_redis_failure("store_to_redis", price_data.symbol, e)
            return False
        except Exception as e:
            logger.error(f"Unexpected error storing to Redis: {e}")
            return False

    async def publish_update(self, price_data: PriceData) -> bool:
        """
        发布价格更新消息到 Redis Pub/Sub。
        
        发布消息到 Redis 频道 "market_update:{symbol}"。
        
        Args:
            price_data: 价格数据
        
        Returns:
            是否发布成功
        
        需求：6.7-6.8
        """
        if not self._is_redis_operation_allowed("publish_update", price_data.symbol):
            return False

        try:
            channel = f"market_update:{price_data.symbol}"

            # 需求：6.8 - 以 JSON 格式包含 symbol、price 和 timestamp
            message = _json_dumps({
                "symbol": price_data.symbol,
                "price": str(price_data.price),
                "real_price": str(price_data.real_price),
                "timestamp": price_data.timestamp.isoformat(),
                "is_mixed": price_data.is_mixed
            })

            # 发布消息
            await self._redis_client.publish(channel, message)
            self._record_redis_success()

            logger.debug(f"Published update to {channel}: price={price_data.price}")
            return True

        except redis.RedisError as e:
            self._record_redis_failure("publish_update", price_data.symbol, e)
            return False
        except Exception as e:
            logger.error(f"Unexpected error publishing to Redis: {e}")
            return False

    async def backfill_minute_start(self, symbol: str, current_ts: datetime) -> int:
        """
        回填当前分钟开头的价格记录。
        
        从 Redis price_history:{symbol} 查询 [分钟起始时间, 当前时间) 范围的记录，
        批量插入到 PostgreSQL price_snapshots 表。
        
        Args:
            symbol: 交易对符号（平台符号）
            current_ts: 当前时间戳
        
        Returns:
            回填的记录数量
        
        需求：1.5, 1.6, 1.7, 1.8, 1.9, 1.10, 6.4
        """
        if not self._is_redis_operation_allowed("backfill_minute_start", symbol):
            return 0

        if not self._db_connected or not self._session_factory:
            logger.warning("PostgreSQL not connected, skipping backfill_minute_start")
            return 0

        try:
            # 需求：1.5 - 计算当前分钟的起始时间（秒和微秒归零）
            minute_start = current_ts.replace(second=0, microsecond=0)

            # 需求：1.6 - 从 Redis 查询 [minute_start, current_ts) 范围的价格记录
            start_ms = int(minute_start.timestamp() * 1000)
            end_ms = int(current_ts.timestamp() * 1000) - 1  # 不包含当前时间

            key = f"price_history:{symbol}"
            records = await self._redis_client.zrangebyscore(
                key,
                min=start_ms,
                max=end_ms
            )
            self._record_redis_success()

            if not records:
                logger.debug(f"No records to backfill for {symbol}")
                return 0

            # 需求：1.7, 1.8, 6.4 - 批量插入到 PostgreSQL
            async with self._session_factory() as session:
                # 需求：1.9 - 使用 ON CONFLICT DO NOTHING 跳过重复记录
                insert_sql = text("""
                    INSERT INTO price_snapshots 
                    (symbol, price, real_price, source, timestamp)
                    VALUES (:symbol, :price, :real_price, :source, :timestamp)
                    ON CONFLICT DO NOTHING
                """)

                inserted_count = 0
                for record_json in records:
                    try:
                        data = _json_loads(record_json)
                        # 需求：1.8 - 使用 source='PRICE_ENGINE_BACKFILL' 标识回填数据
                        result = await session.execute(insert_sql, {
                            "symbol": data["symbol"],
                            "price": Decimal(data["price"]),
                            "real_price": Decimal(data["real_price"]),
                            "source": "PRICE_ENGINE_BACKFILL",
                            "timestamp": datetime.fromisoformat(data["timestamp"])
                        })
                        inserted_count += 1
                    except Exception as e:
                        logger.warning(f"Failed to insert backfill record: {e}")
                        continue

                await session.commit()

            # 需求：1.10 - 记录回填的记录数量到日志
            logger.info(f"Backfilled {inserted_count} records for {symbol}")
            return inserted_count

        except redis.RedisError as e:
            self._record_redis_failure("backfill_minute_start", symbol, e)
            return 0
        except Exception as e:
            # 需求：7.3 - 回填失败时记录警告日志
            logger.warning(f"Backfill failed for {symbol}: {e}")
            return 0

    async def store_to_postgres(self, price_data: PriceData) -> bool:
        """
        异步存储混合价格到 PostgreSQL price_snapshots 表。
        
        仅当 is_mixed=True 时存储，使用指数退避重试机制。
        当 is_mixed=False 时，检查是否需要分钟结尾补足。
        
        Args:
            price_data: 价格数据
        
        Returns:
            是否存储成功
        
        需求：6.4-6.6, 12.1-12.5, 10.1-10.5
        """
        if not self._db_connected or not self._session_factory:
            logger.warning("PostgreSQL not connected, skipping store_to_postgres")
            return False

        # 需求：6.4 - 仅当价格是混合价格时存储
        if price_data.is_mixed:
            return await self._insert_mixed_price(price_data)
        else:
            # 需求：10.1-10.5 - is_mixed=False 时检查是否需要分钟结尾补足 ToDo 这个太高频了，暂时关闭，除非需要1m K线+控盘
            # return await self._check_and_tail_fill(price_data)
            return True

    async def _insert_mixed_price(self, price_data: PriceData) -> bool:
        """
        插入混合价格记录。
        
        Args:
            price_data: 价格数据
        
        Returns:
            是否存储成功
        
        需求：6.5, 6.6, 12.3-12.5
        """
        # 需求：12.4 - 使用指数退避重试最多 3 次
        for attempt in range(self._max_retries):
            try:
                async with self._session_factory() as session:
                    # 需求：6.5, 6.6, 12.3 - 设置 source 为 "PRICE_ENGINE_MIXED"
                    # 包含 symbol、price（混合价格）、real_price（真实价格）、timestamp
                    insert_sql = text("""
                        INSERT INTO price_snapshots 
                        (symbol, price, real_price, source, timestamp)
                        VALUES (:symbol, :price, :real_price, :source, :timestamp)
                    """)

                    await session.execute(insert_sql, {
                        "symbol": price_data.symbol,
                        "price": price_data.price,
                        "real_price": price_data.real_price,
                        "source": "PRICE_ENGINE_MIXED",
                        "timestamp": price_data.timestamp
                    })

                    await session.commit()

                    logger.debug(
                        f"Stored mixed price to PostgreSQL: {price_data.symbol}, "
                        f"price={price_data.price}, real_price={price_data.real_price}"
                    )
                    return True

            except Exception as e:
                # 计算指数退避延迟
                delay = self._retry_delay * (2 ** attempt)

                if attempt < self._max_retries - 1:
                    logger.warning(
                        f"PostgreSQL insert failed (attempt {attempt + 1}/{self._max_retries}), "
                        f"retrying in {delay}s: {e}"
                    )
                    await asyncio.sleep(delay)
                else:
                    # 需求：12.5 - 重试失败后记录错误并继续处理
                    logger.error(
                        f"PostgreSQL insert failed after {self._max_retries} attempts "
                        f"for {price_data.symbol}: {e}"
                    )
                    return False

        return False

    async def _check_and_tail_fill(self, price_data: PriceData) -> bool:
        """
        检查并执行分钟结尾补足。
        
        当 is_mixed=False 时，检查同分钟内是否存在 price != real_price 的记录，
        如果存在则插入当前价格作为补足记录。
        
        Args:
            price_data: 价格数据
        
        Returns:
            是否执行成功
        
        需求：10.1-10.5
        """
        try:
            async with self._session_factory() as session:
                # 需求：10.1, 10.2, 10.5, 6.6 - 使用单条 SQL 检查并插入
                # 查询同分钟内是否存在 price != real_price 的记录
                # 需求：10.5 - 使用 DATE_TRUNC('minute', timestamp) 判断是否在同一分钟内
                tail_fill_sql = text("""
                    INSERT INTO price_snapshots 
                    (symbol, price, real_price, source, timestamp)
                    SELECT :symbol, :price, :real_price, 'PRICE_ENGINE_TAIL_FILL', :timestamp
                    WHERE EXISTS (
                        SELECT 1 FROM price_snapshots
                        WHERE symbol = :check_symbol
                          AND price != real_price
                          AND DATE_TRUNC('minute', timestamp) = DATE_TRUNC('minute', CAST(:check_timestamp AS timestamptz))
                        LIMIT 1
                    )
                    ON CONFLICT DO NOTHING
                """)

                result = await session.execute(tail_fill_sql, {
                    "symbol": price_data.symbol,
                    "price": price_data.price,
                    "real_price": price_data.real_price,
                    "timestamp": price_data.timestamp,
                    "check_symbol": price_data.symbol,
                    "check_timestamp": price_data.timestamp
                })

                await session.commit()

                # 检查是否实际插入了记录
                if result.rowcount > 0:
                    logger.debug(
                        f"Tail-filled price to PostgreSQL: {price_data.symbol}, "
                        f"price={price_data.price}"
                    )

                return True

        except Exception as e:
            # 需求：7.5 - 补足失败时记录错误日志但不影响主流程
            logger.warning(f"Tail fill failed for {price_data.symbol}: {e}")
            return False

    async def store_and_publish(self, price_data: PriceData) -> dict:
        """
        存储价格并发布更新（组合操作）。
        
        执行以下操作：
        1. 创建后台任务存储到 PostgreSQL（非阻塞）
        2. 存储到 Redis 价格历史（price_history）
        3. 发布更新消息
        
        Args:
            price_data: 价格数据
        
        Returns:
            操作结果字典
        
        需求：1.1, 6.1-6.8, 12.1-12.5
        """
        results = {
            "redis_stored": False,
            "price_history_stored": False,
            "published": False,
            "postgres_stored": False
        }

        # 需求：12.2 - 首先创建后台任务存储到 PostgreSQL（非阻塞）
        asyncio.create_task(self._store_to_postgres_background(price_data))

        # 不再写入 market_price:{symbol}，仅保留价格历史用于消费方读取最新值
        results["price_history_stored"] = await self.store_to_price_history(price_data)

        # 需求：6.7-6.8 - 发布更新消息（在 Redis 存储完成后）
        results["published"] = await self.publish_update(price_data)

        # 后台任务：检查和更新 decimal_precision
        asyncio.create_task(self._check_and_update_decimal_precision(price_data.symbol))

        results["postgres_stored"] = True  # 表示任务已启动

        return results

    async def _check_and_update_decimal_precision(self, symbol: str) -> None:
        """
        后台任务：检查和更新 coin_info 表的 decimal_precision 字段。
        
        流程：
        1. 检查对应市场的 decimal_precision 是否为 null
        2. 如果为 null，则从 Redis 的 price_history:{symbol} 中获取最后 10 个数据
        3. 如果有足够的 10 个数据，则判断其中绝大多数价格数据的精度值
        4. 将计算出的精度值存储到对应的 decimal_precision 字段中
        
        Args:
            symbol: 交易对符号（平台符号）
        """
        # 优化：首先检查本地缓存，避免高频调用导致的性能问题
        if symbol in self._symbol_precisions:
            return

        if not self._redis_connected or not self._redis_client:
            logger.warning("Redis not connected, skipping _check_and_update_decimal_precision")
            return

        if not self._db_connected or not self._session_factory:
            logger.warning("PostgreSQL not connected, skipping _check_and_update_decimal_precision")
            return

        try:
            # 1. 检查对应市场的 decimal_precision 是否为 null
            async with self._session_factory() as session:
                # 查询 coin_info 表中的 decimal_precision
                result = await session.execute(
                    text("SELECT decimal_precision FROM coin_info WHERE symbol = :symbol"),
                    {"symbol": symbol}
                )
                row = result.fetchone()

                if row and row[0] is not None:
                    # decimal_precision 已经存在，存入本地缓存并返回
                    # 数据库中存的是指数（如 -2），我们存入缓存时取绝对值作为精度位数
                    self._symbol_precisions[symbol] = int(row[0])
                    return

            # 2. 从 Redis 的 price_history:{symbol} 中获取最后 10 个数据
            key = f"price_history:{symbol}"
            # 获取最后 10 个数据（按时间倒序）
            last_10_records = await self._redis_client.zrevrange(key, 0, 9)

            if len(last_10_records) < 10:
                # 数据不足 10 个，无法判断精度
                logger.debug(f"Not enough data for {symbol}, got {len(last_10_records)} records")
                return

            # 3. 计算每个价格的精度
            precision_counts = {}
            for record_json in last_10_records:
                try:
                    record = _json_loads(record_json)
                    price_str = record["price"]

                    # 使用 Decimal 数据类型获取精度
                    price_decimal = Decimal(price_str)

                    # 获取 Decimal 的指数，指数的负值即为小数位数
                    # 例如：Decimal('123.456').as_tuple().exponent = -3 → 3位小数
                    #       Decimal('123').as_tuple().exponent = 0 → 0位小数
                    precision = price_decimal.as_tuple().exponent
                    # 更新计数
                    if precision in precision_counts:
                        precision_counts[precision] += 1
                    else:
                        precision_counts[precision] = 1
                except Exception as e:
                    logger.warning(f"Failed to parse record: {e}")
                    continue

            if not precision_counts:
                # 没有有效的精度数据
                logger.warning(f"No valid precision data for {symbol}")
                return

            # 4. 选取最小的精度值（即保留最高精度）
            min_precision = min(precision_counts.keys())
            
            # 5. 将计算出的精度值存储到对应的 decimal_precision 字段中
            async with self._session_factory() as session:
                await session.execute(
                    text("UPDATE coin_info SET decimal_precision = :precision WHERE symbol = :symbol"),
                    {"precision": min_precision, "symbol": symbol}
                )
                await session.commit()
            
            # 更新成功后，存入本地缓存
            self._symbol_precisions[symbol] = int(min_precision)
            logger.info(f"Updated decimal_precision for {symbol} to {min_precision}")
        except Exception as e:
            logger.error(f"Error in _check_and_update_decimal_precision for {symbol}: {e}")

    def get_symbol_precision(self, symbol: str) -> Optional[int]:
        """
        获取交易对的精度。
        
        Args:
            symbol: 交易对符号
            
        Returns:
            精度位数（如 2 表示两位小数），如果未缓存则返回 None
        """
        return self._symbol_precisions.get(symbol)

    async def _store_to_postgres_background(self, price_data: PriceData) -> None:
        """
        后台任务：存储到 PostgreSQL。
        
        需求：12.2 - 非阻塞方式存储
        """
        try:
            await self.store_to_postgres(price_data)
        except Exception as e:
            logger.error(f"Background PostgreSQL store failed: {e}")

    @property
    def is_redis_connected(self) -> bool:
        """检查 Redis 是否已连接。"""
        return self._redis_connected

    @property
    def is_postgres_connected(self) -> bool:
        """检查 PostgreSQL 是否已连接。"""
        return self._db_connected

    async def get_cached_price(self, symbol: str) -> Optional[dict]:
        """
        从 Redis 获取缓存的价格。
        
        Args:
            symbol: 平台符号
        
        Returns:
            价格数据字典，不存在返回 None
        """
        if not self._redis_connected or not self._redis_client:
            return None

        try:
            key = f"market_price:{symbol}"
            value = await self._redis_client.get(key)

            if value:
                return _json_loads(value)
            return None

        except Exception as e:
            logger.error(f"Error getting cached price for {symbol}: {e}")
            return None


class PriceHistoryCleanup:
    """
    价格历史清理器
    
    定期清理过期的价格历史数据，保持 Redis 内存使用在合理范围内。
    
    需求：3.1, 3.2, 3.3, 3.4
    """

    def __init__(
        self,
        redis_client: Optional[redis.Redis] = None,
        ttl_seconds: int = 120,
        cleanup_interval: int = 30
    ):
        """
        初始化价格历史清理器。
        
        Args:
            redis_client: Redis 客户端实例
            ttl_seconds: 价格历史有效期（秒），默认 120 秒
            cleanup_interval: 清理任务执行间隔（秒），默认 30 秒
        """
        self._redis_client = redis_client
        self._ttl_seconds = ttl_seconds
        self._cleanup_interval = cleanup_interval
        self._cleanup_task: Optional[asyncio.Task] = None
        self._running: bool = False

        logger.info(
            f"PriceHistoryCleanup initialized: "
            f"ttl={ttl_seconds}s, interval={cleanup_interval}s"
        )

    def set_redis_client(self, redis_client: redis.Redis) -> None:
        """
        设置 Redis 客户端。
        
        Args:
            redis_client: Redis 客户端实例
        """
        self._redis_client = redis_client

    async def cleanup_expired_entries(self, symbol: str, keep_count: int = 100) -> int:
        """
        清理指定交易对的过期条目。

        清理逻辑：
        1. 最近 keep_count 条记录强制保留（无论时间）
        2. 更早的记录如果在 TTL 时间范围内，也需要保留
        3. 只有既不在最近 keep_count 条、又超过 TTL 时间范围的记录才被清理

        Args:
            symbol: 平台符号（如 BTC/TAKER）
            keep_count: 强制保留的最近记录数量，默认 100 条

        Returns:
            删除的条目数量

        需求：3.2 - 清理超时且超量的记录，保留 TTL 时间窗口内的数据
        """
        if not self._redis_client:
            logger.warning("Redis client not set, skipping cleanup")
            return 0

        try:
            key = f"price_history:{symbol}"

            # 获取总记录数
            total_count = await self._redis_client.zcard(key)
            if total_count <= keep_count:
                logger.debug(
                    f"No cleanup needed for {key}: total {total_count} entries "
                    f"<= keep_count {keep_count}"
                )
                return 0

            # 计算 TTL 时间阈值（毫秒级时间戳）
            ttl_threshold_ms = int((datetime.now(timezone.utc).timestamp() - self._ttl_seconds) * 1000)

            # 获取第 keep_count 条记录的 score（从最新往旧数）
            # 索引为 -keep_count 表示倒数第 keep_count 条
            # 例如 keep_count=100, -100 表示倒数第 100 条（即第 101 条从旧往新数）
            keep_threshold_entries = await self._redis_client.zrange(
                key,
                -keep_count,
                -keep_count,
                withscores=True
            )

            if not keep_threshold_entries:
                # 记录数不足 keep_count，无需清理
                return 0

            # 第 keep_count 条记录的时间戳
            keep_threshold_score = keep_threshold_entries[0][1]

            # 清理条件：score < ttl_threshold_ms AND score < keep_threshold_score
            # 即：既超过 TTL 时间，又在强制保留的 keep_count 条之前
            # 取两者的较小值作为清理上限
            cleanup_threshold = min(ttl_threshold_ms, keep_threshold_score)

            # 直接删除 score < cleanup_threshold 的记录
            removed_count = await self._redis_client.zremrangebyscore(
                key,
                '-inf',
                f"({cleanup_threshold}"  # 使用 ( 表示不包含 cleanup_threshold
            )

            if removed_count > 0:
                logger.info(
                    f"Cleaned up {removed_count} old entries from {key} "
                    f"(older than {self._ttl_seconds}s AND before last {keep_count} records, "
                    f"cleanup threshold: {cleanup_threshold}ms)"
                )

            return removed_count

        except redis.RedisError as e:
            logger.error(f"Redis cleanup failed for {symbol}: {e}")
            return 0
        except Exception as e:
            logger.error(f"Unexpected error during cleanup for {symbol}: {e}")
            return 0

    async def cleanup_all_symbols(
        self,
        symbols: list[str],
        keep_count: int = 100
    ) -> dict[str, int]:
        """
        清理所有交易对的过期条目。

        Args:
            symbols: 平台符号列表
            keep_count: 每个交易对保留的记录数量，默认 100 条

        Returns:
            每个交易对删除的条目数量字典

        需求：3.4 - 记录每个交易对移除的条目数量
        """
        results = {}
        total_removed = 0

        for symbol in symbols:
            removed = await self.cleanup_expired_entries(symbol, keep_count)
            results[symbol] = removed
            total_removed += removed

        # 需求：3.4 - 记录清理结果
        if total_removed > 0:
            logger.info(
                f"Cleanup completed: removed {total_removed} entries "
                f"from {len(symbols)} symbols"
            )

        return results

    async def _cleanup_loop(self) -> None:
        """
        清理任务主循环。
        
        需求：3.1, 3.3 - 定期执行清理，按可配置的间隔运行
        """
        logger.info(
            f"Starting cleanup loop with interval {self._cleanup_interval}s"
        )

        while self._running:
            try:
                # 获取所有 price_history:* 键
                if self._redis_client:
                    # 使用 SCAN 获取所有 price_history 键
                    cursor = 0
                    symbols = []

                    while True:
                        cursor, keys = await self._redis_client.scan(
                            cursor=cursor,
                            match="price_history:*",
                            count=100
                        )

                        for key in keys:
                            # 提取符号名称
                            symbol = key.replace("price_history:", "")
                            symbols.append(symbol)

                        if cursor == 0:
                            break

                    if symbols:
                        await self.cleanup_all_symbols(symbols)

                # 需求：3.3 - 按可配置的间隔运行
                await asyncio.sleep(self._cleanup_interval)

            except asyncio.CancelledError:
                logger.info("Cleanup loop cancelled")
                break
            except Exception as e:
                logger.error(f"Error in cleanup loop: {e}")
                # 出错后继续运行，等待下一个周期
                await asyncio.sleep(self._cleanup_interval)

    async def start_cleanup_task(self) -> None:
        """
        启动定期清理任务。
        
        需求：3.1 - 价格引擎运行时定期执行清理
        """
        if self._running:
            logger.warning("Cleanup task is already running")
            return

        self._running = True
        self._cleanup_task = asyncio.create_task(self._cleanup_loop())
        logger.info("Price history cleanup task started")

    async def stop_cleanup_task(self) -> None:
        """
        停止清理任务。
        """
        if not self._running:
            logger.warning("Cleanup task is not running")
            return

        self._running = False

        if self._cleanup_task:
            self._cleanup_task.cancel()
            try:
                await self._cleanup_task
            except asyncio.CancelledError:
                pass
            self._cleanup_task = None

        logger.info("Price history cleanup task stopped")

    @property
    def is_running(self) -> bool:
        """检查清理任务是否正在运行。"""
        return self._running

    @property
    def ttl_seconds(self) -> int:
        """获取 TTL 配置。"""
        return self._ttl_seconds

    @property
    def cleanup_interval(self) -> int:
        """获取清理间隔配置。"""
        return self._cleanup_interval


# 全局价格存储实例
price_storage = PriceStorage()

# 便捷函数
async def store_price(
    symbol: str,
    price: Decimal,
    real_price: Decimal,
    timestamp: datetime,
    is_mixed: bool = True
) -> dict:
    """
    存储价格并发布更新。
    
    Args:
        symbol: 平台符号（如 BTC/TAKER）
        price: 混合价格
        real_price: 真实价格
        timestamp: 时间戳
        is_mixed: 是否为混合价格
    
    Returns:
        操作结果字典
    
    需求：6.1-6.8, 12.1-12.5
    """
    price_data = PriceData(
        symbol=symbol,
        price=price,
        real_price=real_price,
        timestamp=timestamp,
        is_mixed=is_mixed
    )

    return await price_storage.store_and_publish(price_data)


async def connect_storage() -> tuple:
    """
    连接存储服务（Redis 和 PostgreSQL）。
    
    Returns:
        (redis_connected, postgres_connected) 元组
    """
    redis_ok = await price_storage.connect_redis()
    postgres_ok = await price_storage.connect_postgres()
    return redis_ok, postgres_ok


async def close_storage() -> None:
    """关闭存储连接。"""
    await price_storage.close()
