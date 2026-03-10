import asyncio
import logging
import signal
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional
import msgspec

from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

from config import settings
from data_source import TickerData, DataSource
from data_source_manager import DataSourceManager
from priority_queue import PriorityQueueManager, PriceTarget
from calculator import PriceCalculator
from storage import PriceStorage, PriceHistoryCleanup, mask_database_url
from subscription_manager import SubscriptionManager
from redis_listener import RedisListener

logger = logging.getLogger("PriceEngine")
logger.info("PriceEngine JSON backend selected: msgspec")


def _json_dumps(payload: object) -> str:
    return msgspec.json.encode(payload).decode("utf-8")


class PriceEngine:
    """
    价格引擎主服务类
    
    整合所有组件，实现价格引擎的核心功能。
    
    需求：1.1-1.5
    """

    def __init__(self):
        """初始化价格引擎。"""
        logger.info("Initializing Price Engine...")

        # 数据库引擎和会话工厂
        self._db_engine = None
        self._session_factory = None

        # 核心组件
        self._data_source_manager: Optional[DataSourceManager] = None
        self._priority_queue: Optional[PriorityQueueManager] = None
        self._calculator: Optional[PriceCalculator] = None
        self._storage: Optional[PriceStorage] = None
        self._subscription_manager: Optional[SubscriptionManager] = None
        self._redis_listener: Optional[RedisListener] = None
        self._price_history_cleanup: Optional[PriceHistoryCleanup] = None

        # 运行状态
        self._running: bool = False
        self._shutdown_event: asyncio.Event = asyncio.Event()

        # 订阅计数同步任务
        self._subscription_sync_task: Optional[asyncio.Task] = None
        self._subscription_sync_interval: int = 10  # 轮询间隔（秒）

        logger.info("Price Engine initialized")

    async def _connect_database(self) -> bool:
        """
        连接 PostgreSQL 数据库。
        
        Returns:
            是否连接成功
        
        需求：1.2 - 连接到 PostgreSQL 服务
        """
        try:
            logger.info(
                "Connecting to PostgreSQL: %s",
                mask_database_url(settings.DATABASE_URL),
            )

            self._db_engine = create_async_engine(
                settings.DATABASE_URL,
                pool_size=settings.DB_POOL_SIZE,
                max_overflow=settings.DB_MAX_OVERFLOW,
                pool_pre_ping=True,
                echo=False
            )

            self._session_factory = async_sessionmaker(
                self._db_engine,
                class_=AsyncSession,
                expire_on_commit=False
            )

            # 测试连接
            from sqlalchemy import text
            async with self._db_engine.connect() as conn:
                await conn.execute(text("SELECT 1"))

            logger.info("PostgreSQL connected successfully")
            return True

        except Exception as e:
            logger.error(f"Failed to connect to PostgreSQL: {e}")
            return False

    async def _initialize_components(self) -> bool:
        """
        初始化所有组件。
        
        Returns:
            是否初始化成功
        
        需求：1.2 - 连接到 Redis 和 PostgreSQL 服务
        """
        try:
            # 1. 初始化优先队列管理器
            logger.info("Initializing Priority Queue Manager...")
            self._priority_queue = PriorityQueueManager()
            self._priority_queue.set_session_factory(self._session_factory)

            # 2. 初始化价格计算器
            logger.info("Initializing Price Calculator...")
            self._calculator = PriceCalculator()

            # 3. 初始化精度校准器
            logger.info("Initializing Precision Calibrator...")

            # 4. 初始化存储模块
            logger.info("Initializing Price Storage...")
            self._storage = PriceStorage()

            # 连接 Redis
            redis_ok = await self._storage.connect_redis()
            if not redis_ok:
                logger.error("Failed to connect to Redis")
                return False

            # 连接 PostgreSQL（存储模块）
            postgres_ok = await self._storage.connect_postgres(
                session_factory=self._session_factory,
                db_engine=self._db_engine,
            )
            if not postgres_ok:
                logger.error("Failed to connect to PostgreSQL (storage)")
                return False

            # 5. 初始化订阅管理器
            logger.info("Initializing Subscription Manager...")
            self._subscription_manager = SubscriptionManager()

            # 6. 初始化数据源管理器
            logger.info("Initializing Data Source Manager...")
            self._data_source_manager = DataSourceManager()

            # 注册数据源
            logger.info("Registering Data Sources...")

            # 搜集数据源
            data_sources = {}
            for DataSourceClass in DataSource.__subclasses__():
                data_source = DataSourceClass()
                data_sources[data_source.source_type] = data_source
            for data_source_type in settings.DATA_SOURCE_TYPES:
                data_source = data_sources[data_source_type]
                self._data_source_manager.register_data_source(data_source_type, data_source)

            # 设置价格更新回调
            self._data_source_manager.set_price_update_callback(self._on_price_update)

            # 设置订阅管理器的回调函数
            self._subscription_manager.set_subscribe_callback(
                self._data_source_manager.subscribe
            )
            self._subscription_manager.set_unsubscribe_callback(
                self._data_source_manager.unsubscribe
            )
            self._subscription_manager.set_has_future_targets_callback(
                self._priority_queue.has_future_targets
            )

            # 7. 初始化 Redis 监听器
            logger.info("Initializing Redis Listener...")
            self._redis_listener = RedisListener()

            # 设置 Redis 监听器的回调函数
            self._redis_listener.set_on_price_targets_update(
                self._on_price_targets_update
            )
            self._redis_listener.set_on_subscription_request(
                self._on_subscription_request
            )
            self._redis_listener.set_on_subscription_cancel(
                self._on_subscription_cancel
            )

            # 8. 初始化价格历史清理器
            # 需求：3.1, 3.3 - 定期执行过期价格历史条目的清理
            logger.info("Initializing Price History Cleanup...")
            self._price_history_cleanup = PriceHistoryCleanup(
                redis_client=self._storage._redis_client,
                ttl_seconds=settings.PRICE_HISTORY_TTL,
                cleanup_interval=settings.PRICE_HISTORY_CLEANUP_INTERVAL
            )

            logger.info("All components initialized successfully")
            return True

        except Exception as e:
            logger.error(f"Failed to initialize components: {e}")
            return False

    async def _load_price_targets(self) -> bool:
        """
        从 PostgreSQL 加载所有活跃的价格目标到内存。
        
        Returns:
            是否加载成功
        
        需求：1.3 - 从 PostgreSQL 加载所有活跃的价格目标到内存
        """
        try:
            logger.info("Loading price targets from database...")
            await self._priority_queue.load_from_db()

            total_targets = self._priority_queue.get_total_targets_count()
            symbols_count = len(self._priority_queue.get_all_symbols())

            logger.info(
                f"Loaded {total_targets} price targets for {symbols_count} symbols"
            )
            return True

        except Exception as e:
            logger.error(f"Failed to load price targets: {e}")
            # 需求：3.5 - 加载失败时记录错误并继续使用空优先队列
            logger.warning("Continuing with empty priority queues")
            return True  # 继续运行，使用空队列

    async def start(self) -> None:
        """
        启动价格引擎。
        
        执行启动流程：
        1. 连接 Redis/PostgreSQL
        2. 加载价格目标
        3. 加载交易对精度信息
        4. 启动 WebSocket
        5. 启动 Redis 监听器
        6. 启动清理任务
        
        需求：1.1-1.3
        """
        if self._running:
            logger.warning("Price Engine is already running")
            return

        logger.info("=" * 60)
        logger.info("Starting Price Engine...")
        logger.info("=" * 60)

        try:
            # 1. 连接数据库
            # 需求：1.2 - 连接到 PostgreSQL 服务
            db_ok = await self._connect_database()
            if not db_ok:
                raise RuntimeError("Failed to connect to database")

            # 2. 初始化所有组件
            # 需求：1.2 - 连接到 Redis 服务
            components_ok = await self._initialize_components()
            if not components_ok:
                raise RuntimeError("Failed to initialize components")

            # 3. 加载价格目标
            # 需求：1.3 - 从 PostgreSQL 加载所有活跃的价格目标到内存
            await self._load_price_targets()

            # 5. 连接所有数据源
            await self._data_source_manager.connect_all()

            # 6. 启动 Redis 监听器
            await self._redis_listener.start()

            # 7. 启动优先队列清理任务
            await self._priority_queue.start_cleanup_task()

            # 8. 启动价格历史清理任务
            # 需求：3.1 - 价格引擎运行时定期执行清理
            if self._price_history_cleanup:
                await self._price_history_cleanup.start_cleanup_task()

            # 9. 启动订阅计数同步任务
            # 增强健壮性：主动轮询 subscription_count 并同步订阅状态
            self._subscription_sync_task = asyncio.create_task(
                self._run_subscription_sync_loop()
            )
            logger.info("Started subscription count sync task")

            self._running = True

            logger.info("=" * 60)
            logger.info("Price Engine started successfully")
            logger.info("=" * 60)

            # 注册信号处理器
            self._register_signal_handlers()

        except Exception as e:
            logger.error(f"Failed to start Price Engine: {e}")
            await self.stop()
            raise

    async def stop(self) -> None:
        """
        停止价格引擎。
        
        执行优雅关闭：
        1. 停止接收新消息
        2. 关闭 WebSocket 连接
        3. 关闭 Redis 监听器
        4. 停止清理任务
        5. 关闭数据库连接
        
        需求：1.5 - 优雅地关闭所有 WebSocket 连接和数据库连接
        """
        if not self._running:
            logger.warning("Price Engine is not running")
            return

        logger.info("=" * 60)
        logger.info("Stopping Price Engine...")
        logger.info("=" * 60)

        self._running = False
        self._shutdown_event.set()

        try:
            # 1. 停止优先队列清理任务
            if self._priority_queue:
                await self._priority_queue.stop_cleanup_task()

            # 2. 停止价格历史清理任务
            # 需求：3.1 - 引擎停止时停止清理任务
            if self._price_history_cleanup:
                await self._price_history_cleanup.stop_cleanup_task()

            # 3. 停止订阅计数同步任务
            if self._subscription_sync_task:
                self._subscription_sync_task.cancel()
                try:
                    await self._subscription_sync_task
                except asyncio.CancelledError:
                    pass
                self._subscription_sync_task = None
                logger.info("Stopped subscription count sync task")

            # 4. 停止 Redis 监听器
            if self._redis_listener:
                await self._redis_listener.stop()

            # 5. 清理订阅管理器
            if self._subscription_manager:
                await self._subscription_manager.cleanup()

            # 5. 断开所有数据源连接
            # 需求：1.5 - 优雅地关闭所有 WebSocket 连接
            if self._data_source_manager:
                await self._data_source_manager.disconnect_all()

            # 6. 关闭存储连接
            if self._storage:
                await self._storage.close()

            # 8. 关闭数据库引擎
            # 需求：1.5 - 优雅地关闭数据库连接
            if self._db_engine:
                await self._db_engine.dispose()
                logger.info("Database connection closed")

            logger.info("=" * 60)
            logger.info("Price Engine stopped successfully")
            logger.info("=" * 60)

        except Exception as e:
            logger.error(f"Error during shutdown: {e}")

    async def _on_price_update(self, ticker_data: TickerData) -> None:
        """
        处理价格更新回调。
        
        主循环：接收价格 → 计算混合价格 → 检测 is_mixed 状态变化 → 存储和发布
        
        Args:
            ticker_data: 币安 ticker 数据
        
        需求：1.1 - 实现主循环：接收价格 → 计算混合价格 → 存储和发布
        需求：1.1-1.3, 9.1-9.3 - 检测 is_mixed 状态变化，触发混合价格阶段开始/结束处理
        """
        try:
            symbol = ticker_data.platform_symbol
            real_price = ticker_data.price
            timestamp = ticker_data.timestamp

            # 1. 查询下一个价格目标
            # 需求：5.1 - 从优先队列中查找下一个价格目标
            last_expired_target: PriceTarget | None
            next_target, last_expired_target = self._priority_queue.get_next_target(symbol,
                                                                                    current_dt=timestamp,
                                                                                    return_last_expired=True)
            # 如果略过了价格目标，则强制校正
            last_record = self._calculator._get_last_record(symbol)

            # 优先从 coin_info 缓存中获取精度，如果有的话写回 ticker_data.precision
            db_precision = self._storage.get_symbol_precision(symbol)
            if db_precision is not None:
                ticker_data.precision = db_precision
            if last_expired_target and last_record and (last_record.last_ts < last_expired_target.target_time < timestamp):
                mixed_price = last_expired_target.target_price
            else:
                # 2. 计算混合价格
                # 需求：5.1-5.12 - 计算混合价格
                # 获取 tick_size（用于初始化时偏移）
                precision = ticker_data.precision
                tick_size = Decimal(10) ** precision

                mixed_price = self._calculator.calculate_mixed_price(
                    symbol=symbol,
                    current_price=real_price,
                    current_ts=timestamp,
                    next_target=next_target,
                    tick_size=tick_size
                )

            # 3. 校准价格精度
            precision = ticker_data.precision
            if precision > 0:
                quantize_exp = Decimal("1")
            else:
                # 构建量化格式，如 precision=-2 -> "0.01"
                quantize_str = "0." + "0" * (-precision)
                quantize_exp = Decimal(quantize_str)

            calibrated_price = mixed_price.quantize(quantize_exp, rounding=ROUND_HALF_UP)
            # 对真实价格也进行同样的精度校准，用于后续判等
            calibrated_real_price = real_price.quantize(quantize_exp, rounding=ROUND_HALF_UP)

            # 更新内存缓存
            self._calculator._update_cache(symbol, real_price, calibrated_price, timestamp)

            # 4. 计算当前 is_mixed 状态
            # 需求：9.1 - is_mixed = (next_target is not None) or (calibrated_price != calibrated_real_price)
            current_is_mixed = (next_target is not None) or (calibrated_price != calibrated_real_price)

            # 5. 获取上一次 is_mixed 状态（复用 calculator 的缓存）
            # 需求：1.2 - 不存在上一次状态或 last_price == last_mixed_price 时视为 False
            last_is_mixed = False
            if last_record is not None:
                # 同样需要进行精度校准后再比较
                last_calibrated_real_price = last_record.last_price.quantize(quantize_exp, rounding=ROUND_HALF_UP)
                if last_calibrated_real_price != last_record.last_mixed_price:
                    last_is_mixed = True

            # 6. 检测 is_mixed 状态变化
            # 需求：1.3, 9.2, 9.3 - 检测状态变化并触发相应处理
            if current_is_mixed and not last_is_mixed:
                # is_mixed: False → True，混合价格阶段开始
                # 需求：1.4, 9.4, 9.5 - 触发分钟开头回填和新增订阅
                await self._on_mixed_phase_start(symbol, timestamp)
            elif not current_is_mixed and last_is_mixed:
                # is_mixed: True → False，混合价格阶段结束
                # 需求：9.6, 9.7 - 触发减少订阅
                await self._on_mixed_phase_end(symbol)

            # 8. 存储和发布
            # 需求：6.1-6.8, 12.1-12.5 - 存储到 Redis、发布更新、存储到 PostgreSQL
            await self._storage.store_and_publish(
                PriceData(
                    symbol=symbol,
                    price=calibrated_price,
                    real_price=real_price,
                    timestamp=timestamp,
                    is_mixed=current_is_mixed,
                    source_type=ticker_data.source_type
                )
            )

            logger.debug(
                f"[{symbol}] Price updated: "
                f"real={real_price}, mixed={calibrated_price}, "
                f"has_target={next_target is not None}, is_mixed={current_is_mixed}"
            )

        except Exception as e:
            logger.error(f"Error processing price update: {e}")

    async def _on_price_targets_update(self, symbol: str, action: str) -> None:
        """
        处理价格目标更新通知。
        
        Args:
            symbol: 交易对符号（平台符号）
            action: 操作类型（create、update、delete）
        
        需求：4.3-4.4 - 重新加载或移除价格目标
        """
        try:
            logger.info(
                f"Processing price_targets_update: symbol={symbol}, action={action}"
            )

            if action in ("create", "update"):
                # 后台任务：触发初始订阅（在加载价格目标之前）
                # 用于启动币安 WebSocket 推送，让 _on_price_update 能检测到 is_mixed 状态变化
                asyncio.create_task(self._trigger_initial_subscription(symbol))

                # 需求：4.3 - 重新加载指定交易对的活跃价格目标
                await self._priority_queue.load_from_db(symbol)
                logger.info(f"Reloaded price targets for {symbol}")

            elif action == "delete":
                # 需求：4.4 - 从内存中移除指定交易对的对应价格目标
                # 重新加载会自动移除已删除的目标
                await self._priority_queue.load_from_db(symbol)
                logger.info(f"Updated price targets for {symbol} (delete)")

            else:
                logger.warning(f"Unknown action: {action}")

        except Exception as e:
            # 需求：4.9 - 重新加载失败时保留现有缓存并记录错误
            logger.error(f"Error handling price_targets_update for {symbol}: {e}")

    async def _trigger_initial_subscription(self, symbol: str) -> None:
        """
        触发初始订阅（临时订阅，用于启动价格推送）。
        
        当价格目标创建时，如果当前没有用户订阅该交易对，
        需要临时触发一次订阅，让币安 WebSocket 开始推送价格，
        从而让 _on_price_update 能够检测到 is_mixed 状态变化。
        
        流程：
        1. 增加 subscription_count，触发订阅
        2. 等待 5 秒，让 WebSocket 连接并推送价格
        3. 减少 subscription_count，撤回临时订阅
        
        在这 5 秒内，_on_price_update 会被调用，检测到 is_mixed=True，
        触发 _on_mixed_phase_start，建立真正的订阅。
        """
        try:
            redis_client = self._storage._redis_client
            if not redis_client:
                logger.warning(f"Redis client not available, skipping initial subscription for {symbol}")
                return

            # 1. 增加订阅计数
            count = await redis_client.incr(f"subscription_count:{symbol}")
            logger.info(f"Trigger initial subscription for {symbol}, count={count}")

            # 2. 如果是第一个订阅者，发布订阅请求
            if count == 1:
                await redis_client.publish(
                    f"subscription_request:{symbol}",
                    _json_dumps({"symbol": symbol})
                )

            # 3. 等待 5 秒，让 WebSocket 连接并推送价格
            await asyncio.sleep(5)

            # 4. 减少订阅计数
            count = await redis_client.decr(f"subscription_count:{symbol}")
            if count < 0:
                await redis_client.set(f"subscription_count:{symbol}", 0)
                count = 0

            logger.info(f"Initial subscription ended for {symbol}, count={count}")

            # 5. 如果计数归零，发布取消订阅请求
            if count == 0:
                await redis_client.publish(
                    f"subscription_cancel:{symbol}",
                    _json_dumps({"symbol": symbol})
                )

        except Exception as e:
            logger.error(f"Error in _trigger_initial_subscription for {symbol}: {e}")

    async def _on_subscription_request(self, symbol: str) -> None:
        """
        处理订阅请求通知。
        
        Args:
            symbol: 交易对符号（平台符号，如 BTC/TAKER、BTCUSDT、XAUUSD）
        
        需求：4.5 - 检查是否已存在订阅，如不存在则创建币安 WebSocket 订阅
        """
        try:
            logger.info(f"Processing subscription_request for {symbol}")

            # 需求：24.3 - 检查该交易对是否已订阅，如未订阅则动态添加订阅
            await self._subscription_manager.handle_subscribe_request(symbol)

        except Exception as e:
            logger.error(f"Error handling subscription_request for {symbol}: {e}")

    async def _on_subscription_cancel(self, symbol: str) -> None:
        """
        处理取消订阅请求通知。
        
        Args:
            symbol: 交易对符号（平台符号）
        
        需求：4.6 - 检查订阅数，调用优先队列查询函数检查该交易对是否存在价格目标，
                   符合条件则启动 60 秒倒计时
        """
        try:
            logger.info(f"Processing subscription_cancel for {symbol}")

            # 需求：24.4-24.6 - 检查优先队列，决定是否启动倒计时
            await self._subscription_manager.handle_unsubscribe_request(symbol)

        except Exception as e:
            logger.error(f"Error handling subscription_cancel for {symbol}: {e}")

    async def _on_mixed_phase_start(self, symbol: str, timestamp: datetime) -> None:
        """
        混合价格阶段开始时的处理。
        
        执行以下操作：
        1. 后台异步执行分钟开头回填（不阻塞主流程）
        2. 增加 Redis subscription_count:{symbol} 计数
        3. count == 1 时发布 subscription_request:{symbol} 消息
        
        Args:
            symbol: 交易对符号（平台符号）
            timestamp: 当前时间戳
        
        需求：1.4, 1.5, 9.4, 9.5 - 触发分钟开头回填和新增订阅
        """
        try:
            logger.info(f"Mixed phase started for {symbol}")

            # 1. 后台执行分钟开头回填（不阻塞主流程）
            # 需求：1.4, 1.5, 6.5 - 后台异步执行回填
            asyncio.create_task(self._backfill_minute_start_background(symbol, timestamp))

            # 2. 增加订阅计数（视为虚拟用户订阅）
            # 需求：9.4 - 增加 Redis subscription_count:{symbol} 计数
            redis_client = self._storage._redis_client
            if redis_client:
                count = await redis_client.incr(f"subscription_count:{symbol}")
                logger.info(f"Mixed phase subscription for {symbol}, subscription_count={count}")

                # 3. 如果是第一个订阅者，发布订阅请求
                # 需求：9.5 - count == 1 时发布 subscription_request:{symbol} 消息
                if count == 1:
                    await redis_client.publish(
                        f"subscription_request:{symbol}",
                        _json_dumps({"symbol": symbol, "timestamp": timestamp.isoformat()})
                    )
                    logger.info(f"Published subscription_request for {symbol}")
            else:
                logger.warning(f"Redis client not available, skipping subscription management for {symbol}")

        except Exception as e:
            logger.error(f"Error in _on_mixed_phase_start for {symbol}: {e}")

    async def _backfill_minute_start_background(self, symbol: str, timestamp: datetime) -> None:
        """
        后台任务：分钟开头回填。
        
        Args:
            symbol: 交易对符号
            timestamp: 当前时间戳
        
        需求：1.5, 1.6, 1.7, 1.8, 1.9, 1.10, 6.4 - 从 Redis 回填当前分钟开头的价格记录
        """
        try:
            backfilled_count = await self._storage.backfill_minute_start(symbol, timestamp)
            if backfilled_count > 0:
                logger.info(f"Backfilled {backfilled_count} records for {symbol}")
        except Exception as e:
            # 需求：7.3 - 回填失败时记录警告日志但不影响主流程
            logger.warning(f"Background backfill failed for {symbol}: {e}")

    async def _on_mixed_phase_end(self, symbol: str) -> None:
        """
        混合价格阶段结束时的处理。
        
        执行以下操作：
        1. 减少 Redis subscription_count:{symbol} 计数
        2. count == 0 时发布 subscription_cancel:{symbol} 消息
        
        Args:
            symbol: 交易对符号（平台符号）
        
        需求：9.6, 9.7 - 减少订阅计数，触发取消订阅
        """
        try:
            logger.info(f"Mixed phase ended for {symbol}")

            # 1. 减少订阅计数
            # 需求：9.6 - 减少 Redis subscription_count:{symbol} 计数
            redis_client = self._storage._redis_client
            if redis_client:
                count = await redis_client.decr(f"subscription_count:{symbol}")

                # 防止计数变为负数
                if count < 0:
                    await redis_client.set(f"subscription_count:{symbol}", 0)
                    count = 0

                logger.info(f"Mixed phase unsubscription for {symbol}, subscription_count={count}")

                # 2. 如果计数归零，发布取消订阅请求
                # 需求：9.7 - count == 0 时发布 subscription_cancel:{symbol} 消息
                if count == 0:
                    await redis_client.publish(
                        f"subscription_cancel:{symbol}",
                        _json_dumps({"symbol": symbol})
                    )
                    logger.info(f"Published subscription_cancel for {symbol}")
            else:
                logger.warning(f"Redis client not available, skipping subscription management for {symbol}")

        except Exception as e:
            logger.error(f"Error in _on_mixed_phase_end for {symbol}: {e}")

    async def _run_subscription_sync_loop(self) -> None:
        """
        订阅计数同步循环。
        
        每10秒轮询一次 Redis 中所有 subscription_count:* 键，
        根据订阅计数主动同步订阅状态：
        - 计数 > 0：主动订阅对应市场（幂等，多次订阅无影响）
        - 计数 <= 0：主动取消订阅对应市场
        
        增强健壮性：防止因 Pub/Sub 消息丢失导致的订阅状态不一致。
        """
        logger.info(
            f"Starting subscription count sync loop (interval: {self._subscription_sync_interval}s)"
        )

        while self._running:
            try:
                await asyncio.sleep(self._subscription_sync_interval)

                if not self._running:
                    break

                await self._sync_subscription_counts()

            except asyncio.CancelledError:
                logger.info("Subscription sync loop cancelled")
                break
            except Exception as e:
                logger.error(f"Error in subscription sync loop: {e}")

    async def _sync_subscription_counts(self) -> None:
        """
        同步订阅计数。
        
        查询 Redis 中所有 subscription_count:* 键，
        根据计数决定订阅或取消订阅对应市场。
        """
        try:
            redis_client = self._storage._redis_client if self._storage else None
            if not redis_client:
                logger.warning("Redis client not available, skipping subscription sync")
                return

            # 获取所有 subscription_count:* 键
            pattern = "subscription_count:*"
            cursor = 0
            subscription_keys = []

            while True:
                cursor, keys = await redis_client.scan(cursor, match=pattern, count=100)
                subscription_keys.extend(keys)
                if cursor == 0:
                    break

            if not subscription_keys:
                logger.debug("No subscription_count keys found")
                return

            logger.debug(f"Found {len(subscription_keys)} subscription_count keys")

            # 获取所有计数器的值
            pipeline = redis_client.pipeline()
            for key in subscription_keys:
                pipeline.get(key)
            values = await pipeline.execute()

            # 处理每个交易对的订阅状态
            subscribed_count = 0
            unsubscribed_count = 0

            for key, value in zip(subscription_keys, values):
                # 从键名中提取 symbol
                # key 格式: subscription_count:{symbol}
                symbol = key[len("subscription_count:"):]

                if not symbol:
                    continue

                # 解析计数
                try:
                    count = int(value) if value else 0
                except (ValueError, TypeError):
                    count = 0

                # 检查当前订阅状态
                is_currently_subscribed = self._subscription_manager.is_subscribed(symbol) \
                    if self._subscription_manager else False

                # 检查是否有倒计时在运行
                is_countdown_active = self._subscription_manager.is_countdown_active(symbol) \
                    if self._subscription_manager else False

                if count > 0:
                    # 计数大于0，确保已订阅
                    if not is_currently_subscribed:
                        logger.info(
                            f"[Sync] Subscription count for {symbol} is {count}, "
                            f"subscribing to market"
                        )
                        await self._subscription_manager.handle_subscribe_request(symbol)
                        subscribed_count += 1
                    else:
                        logger.debug(
                            f"[Sync] {symbol} already subscribed (count={count})"
                        )
                else:
                    # 计数不大于0，取消订阅
                    if is_currently_subscribed:
                        # 如果已经有倒计时在运行，跳过（避免重复调用）
                        if is_countdown_active:
                            logger.debug(
                                f"[Sync] {symbol} countdown already active, skipping (count={count})"
                            )
                        else:
                            logger.info(
                                f"[Sync] Subscription count for {symbol} is {count}, "
                                f"unsubscribing from market"
                            )
                            await self._subscription_manager.handle_unsubscribe_request(symbol)
                            unsubscribed_count += 1
                    else:
                        logger.debug(
                            f"[Sync] {symbol} already unsubscribed (count={count})"
                        )

            if subscribed_count > 0 or unsubscribed_count > 0:
                logger.info(
                    f"Subscription sync completed: {subscribed_count} subscribed, "
                    f"{unsubscribed_count} unsubscribed"
                )
            else:
                logger.debug("Subscription sync completed: no changes needed")

        except Exception as e:
            logger.error(f"Error syncing subscription counts: {e}")

    def _register_signal_handlers(self) -> None:
        """注册信号处理器，用于优雅关闭。"""

        def signal_handler(sig):
            logger.info(f"Received signal {sig}, initiating shutdown...")
            asyncio.create_task(self.stop())

        try:
            loop = asyncio.get_event_loop()
            for sig in (signal.SIGTERM, signal.SIGINT):
                loop.add_signal_handler(sig, lambda s=sig: signal_handler(s))
        except NotImplementedError:
            # Windows 不支持 add_signal_handler
            pass

    async def wait_for_shutdown(self) -> None:
        """等待关闭信号。"""
        await self._shutdown_event.wait()

    @property
    def is_running(self) -> bool:
        """检查价格引擎是否正在运行。"""
        return self._running

    def get_stats(self) -> dict:
        """
        获取价格引擎统计信息。
        
        Returns:
            统计信息字典
        """
        stats = {
            "running": self._running,
            "components": {
                "data_source_manager": {
                    "data_sources": [ds.source_type for ds in
                                     self._data_source_manager.data_sources] if self._data_source_manager else [],
                    "connected_data_sources": [ds.source_type for ds in
                                               self._data_source_manager.get_connected_data_sources()] if self._data_source_manager else [],
                    "supported_symbols_by_source": self._data_source_manager.get_supported_symbols_by_source() if self._data_source_manager else {},
                    "all_supported_symbols": list(
                        self._data_source_manager.get_all_supported_symbols()) if self._data_source_manager else []
                },
                "priority_queue": {
                    "total_targets": self._priority_queue.get_total_targets_count() if self._priority_queue else 0,
                    "symbols_count": len(self._priority_queue.get_all_symbols()) if self._priority_queue else 0
                },
                "calculator": {
                    "cached_symbols": self._calculator.get_cached_symbols() if self._calculator else [],
                    "cache_size": self._calculator.get_cache_size() if self._calculator else 0
                },
                "storage": {
                    "redis_connected": self._storage.is_redis_connected if self._storage else False,
                    "postgres_connected": self._storage.is_postgres_connected if self._storage else False
                },
                "subscription_manager": self._subscription_manager.get_stats() if self._subscription_manager else {},
                "redis_listener": self._redis_listener.get_stats() if self._redis_listener else {},
                "price_history_cleanup": {
                    "running": self._price_history_cleanup.is_running if self._price_history_cleanup else False,
                    "ttl_seconds": self._price_history_cleanup.ttl_seconds if self._price_history_cleanup else 0,
                    "cleanup_interval": self._price_history_cleanup.cleanup_interval if self._price_history_cleanup else 0
                },
                "subscription_sync": {
                    "running": self._subscription_sync_task is not None and not self._subscription_sync_task.done(),
                    "interval_seconds": self._subscription_sync_interval
                }
            }
        }

        return stats


# 导入 PriceData（用于类型提示）
from storage import PriceData

async def main():
    """
    主函数。
    
    启动价格引擎并等待关闭信号。
    """
    price_engine = PriceEngine()
    try:
        # 启动价格引擎
        await price_engine.start()

        # 等待关闭信号
        await price_engine.wait_for_shutdown()

    except KeyboardInterrupt:
        logger.info("Received keyboard interrupt")
    except Exception as e:
        logger.error(f"Fatal error: {e}")
    finally:
        # 确保优雅关闭
        await price_engine.stop()


if __name__ == "__main__":
    # 运行主函数
    asyncio.run(main())
