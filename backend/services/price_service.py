"""
价格服务模块

提供缓存优先的价格获取功能，支持回退到多数据源 API。

需求：2.1-2.6
"""
import logging
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from typing import Optional, Tuple, List, Dict, Any
from collections import OrderedDict
from sqlalchemy.ext.asyncio import AsyncSession
import msgspec

import redis.asyncio as redis

from config import settings
from models import PriceSnapshot
from .base_data_source import BaseDataSource, DataSourceAPIError, PriceDataUnavailableError

logger = logging.getLogger(__name__)


def _json_loads(payload: str) -> Dict[str, Any]:
    return msgspec.json.decode(payload)


_JSON_DECODE_ERROR = msgspec.DecodeError
_JSON_BACKEND = "msgspec"


class PriceData:
    """价格数据类"""

    def __init__(
            self,
            symbol: str,
            price: Decimal,
            real_price: Decimal,
            timestamp: datetime,
            is_mixed: bool
    ):
        self.symbol = symbol
        self.price = price
        self.real_price = real_price
        self.timestamp = timestamp
        self.is_mixed = is_mixed

    @classmethod
    def from_dict(cls, data: dict) -> "PriceData":
        """从字典创建 PriceData 实例"""
        return cls(
            symbol=data["symbol"],
            price=Decimal(str(data["price"])),
            real_price=Decimal(str(data["real_price"])),
            timestamp=datetime.fromisoformat(data["timestamp"]),
            is_mixed=data["is_mixed"]
        )


class PriceService:
    """
    价格服务（单例模式）
    
    提供缓存优先的价格获取功能，支持多数据源自动路由。
    
    需求：2.1-2.6
    """

    _instance = None
    _initialized = False

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    # 价格来源常量
    SOURCE_REDIS_CACHE = "REDIS_CACHE"
    SOURCE_TICKER = "SOURCE_TICKER"
    SOURCE_KLINE = "SOURCE_KLINE"

    def __init__(self):
        """初始化价格服务（仅首次调用时执行）"""
        if PriceService._initialized:
            return
        PriceService._initialized = True

        self._redis_client: Optional[redis.Redis] = None
        self._redis_connected: bool = False

        # 需求：2.3 - 缓存价格最大有效期（秒）
        self._cache_max_age_seconds: float = getattr(
            settings, 'PRICE_CACHE_MAX_AGE', 2.0
        )

        self._data_sources: OrderedDict[str, BaseDataSource] = OrderedDict()
        # 初始化数据源管理
        self._init_data_sources()
        logger.info(f"PriceService JSON backend selected: {_JSON_BACKEND}")

    def _init_data_sources(self):
        """初始化数据源管理
        
        自动发现并注册所有数据源，按配置文件顺序排序。
        完全参考 price_engine 的实现方式。
        """
        # 1. 自动发现所有数据源子类
        data_sources = {}
        for DataSourceClass in BaseDataSource.__subclasses__():
            try:
                data_source = DataSourceClass()
                data_sources[data_source.source_type] = data_source
                logger.info(f"Discovered data source: {data_source.source_type}")
            except Exception as e:
                logger.error(f"Failed to initialize data source {DataSourceClass.__name__}: {e}")

        # 2. 按配置文件顺序注册数据源
        for source_type in settings.DATA_SOURCE_TYPES:
            if source_type in data_sources:
                self._data_sources[source_type] = data_sources[source_type]
                logger.info(f"Registered data source: {source_type}")

        logger.info(f"Total registered data sources: {len(self._data_sources)}")

    @classmethod
    async def create_instance(cls) -> "PriceService":
        """创建 PriceService 实例"""
        instance = cls()
        if not instance.is_redis_connected: await instance.connect_redis()
        return instance

    async def connect_redis(self) -> bool:
        """
        连接 Redis。
        
        连接到价格引擎使用的 Redis 数据库（数据库 2），
        以获取价格引擎存储的价格历史数据。
        
        Returns:
            是否连接成功
        """
        try:
            # 使用价格引擎的 Redis 数据库（数据库 2）
            # 价格引擎将价格历史存储在 redis://redis:6379/2
            redis_url = getattr(settings, 'PRICE_ENGINE_REDIS_URL', 'redis://redis:6379/2')

            self._redis_client = redis.from_url(
                redis_url,
                encoding="utf-8",
                decode_responses=True,
                socket_connect_timeout=getattr(settings, 'REDIS_CONNECTION_TIMEOUT', 5),
                socket_timeout=getattr(settings, 'REDIS_OPERATION_TIMEOUT', 2)
            )

            # 测试连接
            await self._redis_client.ping()
            self._redis_connected = True
            logger.info(f"PriceService Redis 连接成功: {redis_url}")
            return True

        except (redis.ConnectionError, redis.TimeoutError) as e:
            logger.warning(f"PriceService Redis 连接失败，将降级到币安 API: {e}")
            self._redis_connected = False
            self._redis_client = None
            return False
        except Exception as e:
            logger.error(f"PriceService Redis 连接时发生未预期错误: {e}")
            self._redis_connected = False
            self._redis_client = None
            return False

    async def close(self) -> None:
        """关闭连接"""
        if self._redis_client:
            try:
                await self._redis_client.close()
                logger.info("PriceService Redis 连接已关闭")
            except Exception as e:
                logger.warning(f"关闭 PriceService Redis 连接时出错: {e}")
            finally:
                self._redis_client = None
                self._redis_connected = False

        if self._binance_service:
            await self._binance_service.close()

    async def get_cached_price(self, symbol: str) -> Optional[PriceData]:
        """
        从 Redis 缓存获取最新价格。
        
        使用 ZREVRANGE 从 price_history:{symbol} 有序集合中获取最新一条记录。
        
        Args:
            symbol: 平台符号（如 BTC/TAKER、BTCUSDT、XAUUSD）
        
        Returns:
            价格数据，不存在返回 None
        
        Redis 操作:
            ZREVRANGE price_history:{symbol} 0 0
        
        需求：2.2 - 从有序集合中仅查询最新的一条记录
        """
        if not self._redis_connected or not self._redis_client:
            logger.debug(f"Redis 未连接，无法获取缓存价格: {symbol}")
            return None

        try:
            key = f"price_history:{symbol}"

            # 需求：2.2 - 使用 ZREVRANGE 获取 score 最大的单个条目
            results = await self._redis_client.zrevrange(
                key, 0, 0, withscores=False
            )

            if not results:
                logger.debug(f"缓存中无价格数据: {symbol}")
                return None

            # 解析 JSON 数据
            data = _json_loads(results[0])
            price_data = PriceData.from_dict(data)

            logger.debug(
                f"从缓存获取价格: {symbol}, "
                f"price={price_data.price}, timestamp={price_data.timestamp}"
            )

            return price_data

        except _JSON_DECODE_ERROR as e:
            logger.error(
                f"解析缓存价格 JSON 失败 ({symbol}), backend={_JSON_BACKEND}: {e}"
            )
            return None
        except redis.RedisError as e:
            logger.warning(f"Redis 读取失败 ({symbol}): {e}")
            return None
        except Exception as e:
            logger.error(f"获取缓存价格时发生未预期错误 ({symbol}): {e}")
            return None

    def _is_price_fresh(self, timestamp: datetime) -> bool:
        """
        检查价格是否在有效期内。
        
        Args:
            timestamp: 价格时间戳
        
        Returns:
            是否在有效期内（2 秒）
        
        需求：2.3 - 缓存价格的时间戳在当前时间 2 秒以内
        """
        now = datetime.now(timezone.utc)

        # 确保 timestamp 有时区信息
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)

        age_seconds = (now - timestamp).total_seconds()
        is_fresh = age_seconds <= self._cache_max_age_seconds

        logger.debug(
            f"价格新鲜度检查: age={age_seconds:.3f}s, "
            f"max_age={self._cache_max_age_seconds}s, fresh={is_fresh}"
        )

        return is_fresh

    async def get_price_at_time(
            self,
            symbol: str,
            target_time: datetime
    ) -> Optional[PriceData]:
        """
        获取指定时间点之前最近的价格。
        
        使用 ZREVRANGEBYSCORE 从 price_history:{symbol} 有序集合中
        获取时间戳小于 target_time 的最新一条记录。
        
        Args:
            symbol: 平台符号（如 BTC/TAKER）
            target_time: 目标时间点
        
        Returns:
            价格数据，不存在返回 None
        
        Redis 操作:
            ZREVRANGEBYSCORE price_history:{symbol} (target_time_ms -inf LIMIT 0 1
            注意：max 参数前的括号表示排除边界值
        """
        if not self._redis_connected or not self._redis_client:
            logger.debug(f"Redis 未连接，无法获取历史价格: {symbol}")
            return None

        try:
            key = f"price_history:{symbol}"

            # 确保 target_time 有时区信息
            if target_time.tzinfo is None:
                target_time = target_time.replace(tzinfo=timezone.utc)

            # 转换为毫秒级时间戳
            target_time_ms = int(target_time.timestamp() * 1000)

            # 使用 ZREVRANGEBYSCORE 获取 target_time 之前最近的价格
            # max=f"({target_time_ms}" 使用括号排除边界值，获取严格小于 target_time 的记录
            # min=-inf, 按 score 降序，取第一条
            results = await self._redis_client.zrevrangebyscore(
                key,
                max=f"({target_time_ms}",
                min="-inf",
                start=0,
                num=1
            )

            if not results:
                logger.debug(
                    f"缓存中无 {target_time.isoformat()} 之前的价格数据: {symbol}"
                )
                return None

            # 解析 JSON 数据
            data = _json_loads(results[0])
            price_data = PriceData.from_dict(data)

            logger.debug(
                f"从缓存获取历史价格: {symbol}, "
                f"price={price_data.price}, "
                f"price_timestamp={price_data.timestamp}, "
                f"target_time={target_time}"
            )

            return price_data

        except _JSON_DECODE_ERROR as e:
            logger.error(
                f"解析缓存价格 JSON 失败 ({symbol}), backend={_JSON_BACKEND}: {e}"
            )
            return None
        except redis.RedisError as e:
            logger.warning(f"Redis 读取失败 ({symbol}): {e}")
            return None
        except Exception as e:
            logger.error(f"获取历史价格时发生未预期错误 ({symbol}): {e}")
            return None

    async def get_current_price(
            self,
            symbol: str,
            allow_fallback: bool = True
    ) -> Tuple[Decimal, str]:
        """
        获取当前价格（缓存优先）。
        
        优先从 Redis 缓存获取价格，缓存过期或不可用时回退到合适的数据源。
        
        Args:
            symbol: 平台符号（如 BTC/TAKER、BTCUSDT、XAUUSD）
            allow_fallback: 是否允许回退到数据源 API
        
        Returns:
            (价格, 来源) 元组
            来源: "REDIS_CACHE" 或具体数据源来源
        
        Raises:
            PriceDataUnavailableError: 无法获取价格
        
        需求：2.1, 2.3, 2.4, 2.5, 2.6
        """
        # 需求：2.1 - 首先尝试从 Redis 缓存获取价格
        cached_price = await self.get_cached_price(symbol)

        if cached_price is not None:
            # 需求：2.3 - 检查缓存价格是否在有效期内
            if self._is_price_fresh(cached_price.timestamp):
                logger.info(
                    f"使用缓存价格: {symbol}, price={cached_price.price}, "
                    f"source={self.SOURCE_REDIS_CACHE}"
                )
                # 需求：2.6 - 返回来源 "REDIS_CACHE"
                return cached_price.price, self.SOURCE_REDIS_CACHE
            else:
                logger.debug(f"缓存价格已过期: {symbol}")

        # 需求：2.4, 2.5 - 缓存过期或不可用时回退到数据源 API
        if not allow_fallback:
            raise PriceDataUnavailableError(
                f"缓存价格不可用且不允许回退: {symbol}"
            )

        logger.info(f"回退到数据源获取价格: {symbol}")

        try:
            # 获取合适的数据源
            data_source, source_constant = await self._get_data_source_for_symbol(symbol)

            # 转换为数据源特定的符号格式
            data_source_symbol = data_source.convert_symbol(symbol)

            # 从数据源 API 获取价格
            price = await data_source.get_current_price(data_source_symbol)

            logger.info(
                f"从数据源获取价格: {symbol}, price={price}, "
                f"source={source_constant}, data_source={data_source.source_type}"
            )

            # 需求：2.6 - 返回来源
            return price, source_constant

        except (DataSourceAPIError, PriceDataUnavailableError) as e:
            logger.error(f"从数据源获取价格失败 ({symbol}): {e}")
            raise PriceDataUnavailableError(
                f"无法获取价格 ({symbol}): {str(e)}"
            ) from e

    @property
    def is_redis_connected(self) -> bool:
        """检查 Redis 是否已连接"""
        return self._redis_connected

    async def _get_data_source_for_symbol(self, symbol: str) -> Tuple[BaseDataSource, str]:
        """根据平台符号选择合适的数据源
        
        优先检查手动市场数据源映射，然后按注册顺序检查数据源是否支持该符号
        
        Args:
            symbol: 市场符号（如 BTC/TAKER、BTCUSDT、XAUUSD）
            
        Returns:
            (数据源实例, 来源常量)
        """
        if not self._data_sources:
            logger.warning("No data sources registered")
            raise PriceDataUnavailableError("No data sources available")

        # 1. Check manual market datasource mapping (highest priority)
        if symbol in settings.MANUAL_MARKET_DATASOURCE_MAPPING:
            manual_source_type = settings.MANUAL_MARKET_DATASOURCE_MAPPING[symbol]
            if manual_source_type in self._data_sources:
                manual_data_source = self._data_sources[manual_source_type]
                data_source_symbol = manual_data_source.convert_symbol(symbol)
                if await manual_data_source.supports_symbol(data_source_symbol):
                    logger.debug(f"Selected manual DataSource {manual_source_type} for symbol {symbol}")
                    return manual_data_source, self.SOURCE_TICKER
                else:
                    logger.warning(f"Manual DataSource {manual_source_type} does not support symbol {symbol}, falling back to auto selection")
            else:
                logger.warning(f"Manual DataSource {manual_source_type} not registered, falling back to auto selection")
        
        # 2. 按注册顺序检查数据源是否支持该符号
        for source_type, data_source in self._data_sources.items():
            if await data_source.supports_symbol(data_source.convert_symbol(symbol)):
                logger.debug(f"Selected DataSource {source_type} for symbol {symbol}")
                # 返回对应的来源常量
                return data_source, self.SOURCE_TICKER
        return data_source, self.SOURCE_TICKER

    @property
    def cache_max_age_seconds(self) -> float:
        """获取缓存最大有效期（秒）"""
        return self._cache_max_age_seconds

    @staticmethod
    async def create_price_snapshot(db: AsyncSession,
                                    symbol: str,
                                    price: Decimal,
                                    source: str,
                                    position_id: Optional[int] = None
                                    ) -> 'PriceSnapshot':
        """
        创建价格快照记录

        Args:
            db: 数据库会话
            symbol: 平台市场的交易对符号，如 BTC/TAKER、BTCUSDT、XAUUSD
            price: 价格
            source: 价格来源，"SOURCE_TICKER"、"SOURCE_KLINE"、"REDIS_CACHE" 或 "SOURCE_KLINE_CACHE"
            position_id: 关联的持仓 ID（可选）

        Returns:
            PriceSnapshot: 创建的价格快照记录

        Raises:
            ValueError: 参数验证失败
        
        Note:
            - 价格快照用于审计和追溯
            - 每次价格查询都应该创建快照记录
            - 开仓和平仓时应该关联 position_id
            - REDIS_CACHE 来源表示价格从价格引擎的 Redis 缓存获取
        """
        # 导入模型
        from models.price_snapshot import PriceSnapshot

        # 验证参数 - 支持多数据源来源（包括缓存命中后的来源）
        supported_sources = {
            "REDIS_CACHE", "SOURCE_TICKER", "SOURCE_KLINE", "SOURCE_KLINE_CACHE"
        }
        if source not in supported_sources:
            raise ValueError(
                f"Invalid source: {source}. "
                f"Must be one of: {', '.join(supported_sources)}"
            )

        if price <= 0:
            raise ValueError(f"Price must be positive, got {price}")

        logger.info(
            f"Creating price snapshot: symbol={symbol}, price={price}, "
            f"source={source}, position_id={position_id}"
        )

        # 创建价格快照记录
        snapshot = PriceSnapshot(
            symbol=symbol,
            price=price,
            source=source,
            position_id=position_id,
            timestamp=datetime.now(timezone.utc)
        )

        db.add(snapshot)
        await db.flush()  # 刷新以获取 ID，但不提交事务

        logger.info(f"Price snapshot created with ID: {snapshot.id}")

        return snapshot

    async def get_prev_kline_close_price(
            self,
            symbol: str,
            interval: str,
            end_time: datetime
    ) -> Decimal:
        """
        获取指定时间前面的 K 线收盘价（带重试机制）

        Args:
            symbol: 平台交易对符号，如 BTC/TAKER、BTCUSDT、XAUUSD
            interval: K 线周期，如 "1m", "15m", "1h", "4h", "1d", "1w"
            end_time: 结束时间（UTC），获取该时间之前最近一根 K 线的收盘价

        Returns:
            Decimal: K 线收盘价
        """
        # 获取合适的数据源
        data_source, _ = await self._get_data_source_for_symbol(symbol)

        # 转换为数据源特定的符号格式
        data_source_symbol = data_source.convert_symbol(symbol)

        logger.info(f"Getting K line close price for {symbol} using {data_source.source_type} data source")

        # 获取价格
        return await data_source.get_prev_kline_close_price(source_symbol=data_source_symbol, interval=interval,
                                                            end_time=end_time)

    async def get_klines(
            self,
            symbol: str,
            interval: str,
            limit: int = 500,
            start_time: Optional[datetime] = None,
            end_time: Optional[datetime] = None
    ) -> List[Dict[str, Any]]:
        """
        获取 K 线数据列表

        Args:
            symbol: 市场符号（如 BTC/TAKER、BTCUSDT、XAUUSD、EURUSDT）
            interval: K 线周期，如 "1m", "5m", "15m", "1h", "4h", "1d"
            limit: 返回的 K 线数量，默认 500，最大 1000
            start_time: 开始时间（UTC，可选）
            end_time: 结束时间（UTC，可选）

        Returns:
            List[Dict[str, Any]]: K 线数据列表，每个元素包含：
                - open_time: 开盘时间（毫秒时间戳）
                - open: 开盘价
                - high: 最高价
                - low: 最低价
                - close: 收盘价
                - volume: 成交量
                - close_time: 收盘时间（毫秒时间戳）
                - quote_volume: 成交额
                - trades: 成交笔数
                - taker_buy_volume: 主动买入成交量
                - taker_buy_quote_volume: 主动买入成交额
        """
        # 获取合适的数据源
        data_source, _ = await self._get_data_source_for_symbol(symbol)

        # 转换为数据源特定的符号格式
        data_source_symbol = data_source.convert_symbol(symbol)

        logger.info(f"Getting K lines for {symbol} using {data_source.source_type} data source")

        # 从数据源获取 K 线数据
        return await data_source.get_klines(source_symbol=data_source_symbol,
                                            interval=interval,
                                            limit=limit,
                                            start_time=start_time,
                                            end_time=end_time)

    async def get_daily_open_price(self, symbol: str, force_update: bool = False) -> Optional[Decimal]:
        """
        获取当日开盘价。
        
        优先从 Redis 缓存获取，如果不存在或 force_update=True 则从日 K 线获取并缓存。
        缓存有效期至当日结束 (24:00 UTC)。
        """
        if not self._redis_connected or not self._redis_client:
            await self.connect_redis()

        redis_key = f"market:daily_open:{symbol}"

        # 1. 尝试从缓存获取 (除非强制更新)
        if self._redis_connected and not force_update:
            try:
                cached_open = await self._redis_client.get(redis_key)
                if cached_open:
                    return Decimal(cached_open)
            except Exception as e:
                logger.warning(f"Failed to get cached open price for {symbol}: {e}")

        # 2. 从日 K 线获取
        try:
            klines = await self.get_klines(symbol, interval="1d", limit=1)
            if not klines:
                logger.warning(f"No daily klines found for {symbol}")
                return None

            open_price = Decimal(str(klines[0]["open"]))

            # 3. 存入缓存
            if self._redis_connected:
                # 计算到当日结束的秒数 (UTC)
                now = datetime.now(timezone.utc)
                tomorrow = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
                ttl = int((tomorrow - now).total_seconds())

                if ttl > 0:
                    await self._redis_client.set(redis_key, str(open_price), ex=ttl)
                    logger.info(f"Cached daily open price for {symbol}: {open_price}, ttl={ttl}s")

            return open_price
        except Exception as e:
            logger.error(f"Failed to get daily open price for {symbol}: {e}")
            return None
