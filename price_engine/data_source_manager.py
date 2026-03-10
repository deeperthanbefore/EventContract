import logging
from typing import List, Optional, Callable
from collections import OrderedDict
from data_source import DataSource,TickerData
from config import settings

logger = logging.getLogger(__name__)


class DataSourceManager:
    """
    数据源管理器
    
    负责管理多个数据源的注册、连接、订阅和数据分发。
    按注册顺序确定数据源优先级，支持自动选择合适的数据源。
    """
    
    def __init__(self):
        """初始化数据源管理器
        """
        # 有序字典，按注册顺序保存数据源类型到数据源实例的映射
        self._source_registry: OrderedDict[str, DataSource] = OrderedDict()
        # 价格更新回调函数
        self._price_update_callback: Optional[Callable] = None
    
    def register_data_source(self, source_type: str, data_source: DataSource) -> None:
        """注册数据源，按注册顺序确定优先级
        
        Args:
            source_type: 数据源类型标识（如 'binance', 'tiingo'）
            data_source: 数据源实例
        """
        if source_type not in self._source_registry:
            # 设置数据源的价格更新回调
            data_source.set_price_update_callback(self._on_price_update)
            # 添加到注册列表
            self._source_registry[source_type] = data_source
            logger.info(f"DataSource {source_type} registered successfully")
        else:
            logger.warning(f"DataSource {source_type} already registered")
    
    def unregister_data_source(self, source_type: str) -> bool:
        """注销数据源
        
        Args:
            source_type: 数据源类型标识
            
        Returns:
            注销是否成功
        """
        if source_type in self._source_registry:
            del self._source_registry[source_type]
            logger.info(f"DataSource {source_type} unregistered successfully")
            return True
        logger.warning(f"DataSource {source_type} not found")
        return False
    
    async def connect_all(self) -> bool:
        """连接所有注册的数据源
        
        Returns:
            是否所有数据源都连接成功
        """
        logger.info(f"Connecting all data sources: {list(self._source_registry.keys())}")
        success_count = 0
        total_count = len(self._source_registry)
        
        for source_type, data_source in self._source_registry.items():
            try:
                if await data_source.connect():
                    success_count += 1
                    logger.info(f"DataSource {source_type} connected successfully")
                else:
                    logger.error(f"Failed to connect DataSource {source_type}")
            except Exception as e:
                logger.error(f"Exception when connecting DataSource {source_type}: {e}")
        
        logger.info(f"DataSource connection summary: {success_count}/{total_count} connected successfully")
        return success_count == total_count
    
    async def disconnect_all(self) -> bool:
        """断开所有注册的数据源连接
        
        Returns:
            是否所有数据源都断开成功
        """
        logger.info(f"Disconnecting all data sources: {list(self._source_registry.keys())}")
        success_count = 0
        total_count = len(self._source_registry)
        
        for source_type, data_source in self._source_registry.items():
            try:
                if await data_source.disconnect():
                    success_count += 1
                    logger.info(f"DataSource {source_type} disconnected successfully")
                else:
                    logger.error(f"Failed to disconnect DataSource {source_type}")
            except Exception as e:
                logger.error(f"Exception when disconnecting DataSource {source_type}: {e}")
        
        logger.info(f"DataSource disconnection summary: {success_count}/{total_count} disconnected successfully")
        return success_count == total_count
    
    async def load_all_supported_symbols(self) -> None:
        """加载所有数据源支持的符号
        """
        logger.info("Loading supported symbols for all data sources")
        
        for source_type, data_source in self._source_registry.items():
            try:
                if data_source.connected:
                    supported_symbols = await data_source.load_supported_symbols()
                    logger.info(f"DataSource {source_type} loaded {len(supported_symbols)} supported symbols")
            except Exception as e:
                logger.error(f"Exception when loading supported symbols for DataSource {source_type}: {e}")
    
    def get_suitable_data_source(self, platform_symbol: str) -> Optional[DataSource]:
        """根据平台符号选择合适的数据源
        
        1. 优先检查手动配置的市场数据源映射
        2. 按注册顺序检查数据源是否支持该符号，返回第一个支持的数据源。
        3. 如果没有数据源支持，返回最后一个数据源作为兜底。
        
        Args:
            platform_symbol: 平台符号（如 BTC/TAKER、BTCUSDT、XAUUSD）
            
        Returns:
            合适的数据源实例，如果没有注册数据源则返回None
        """
        if not self._source_registry:
            logger.warning("No data sources registered")
            return None
        
        # 1. Check manual market datasource mapping (highest priority)
        if platform_symbol in settings.MANUAL_MARKET_DATASOURCE_MAPPING:
            manual_source_type = settings.MANUAL_MARKET_DATASOURCE_MAPPING[platform_symbol]
            if manual_source_type in self._source_registry:
                manual_data_source = self._source_registry[manual_source_type]
                if manual_data_source.supports_symbol(platform_symbol):
                    logger.debug(f"Selected manual DataSource {manual_source_type} for symbol {platform_symbol}")
                    return manual_data_source
                else:
                    logger.warning(f"Manual DataSource {manual_source_type} does not support symbol {platform_symbol}, falling back to auto selection")
            else:
                logger.warning(f"Manual DataSource {manual_source_type} not registered, falling back to auto selection")
        
        # 2. 按注册顺序检查数据源是否支持该符号
        for source_type, data_source in self._source_registry.items():
            if data_source.supports_symbol(platform_symbol):
                logger.debug(f"Selected DataSource {source_type} for symbol {platform_symbol}")
                return data_source
        
        # 3. 所有数据源都不支持，返回最后一个数据源作为兜底
        return data_source
    
    async def subscribe(self, platform_symbol: str) -> bool:
        """根据平台符号选择合适的数据源并订阅
        
        Args:
            platform_symbol: 平台符号（如 BTC/TAKER、BTCUSDT、XAUUSD、EURUSDT）
            
        Returns:
            订阅是否成功
        """
        # 选择合适的数据源
        data_source = self.get_suitable_data_source(platform_symbol)
        if not data_source:
            logger.error(f"Failed to find suitable DataSource for symbol {platform_symbol}")
            return False
        
        # 确保数据源已连接
        if not data_source.connected:
            logger.warning(f"DataSource {data_source.source_type} not connected, attempting to connect")
            if not await data_source.connect():
                logger.error(f"Failed to connect DataSource {data_source.source_type} for symbol {platform_symbol}")
                return False
        
        # 订阅符号
        return await data_source.subscribe(platform_symbol)
    
    async def unsubscribe(self, platform_symbol: str) -> bool:
        """根据平台符号选择合适的数据源并取消订阅
        
        Args:
            platform_symbol: 平台符号（如 BTC/TAKER）
            
        Returns:
            取消订阅是否成功
        """
        # 选择合适的数据源
        data_source = self.get_suitable_data_source(platform_symbol)
        if not data_source:
            logger.error(f"Failed to find suitable DataSource for symbol {platform_symbol}")
            return False
        
        # 确保数据源已连接
        if not data_source.connected:
            logger.warning(f"DataSource {data_source.source_type} not connected, skipping unsubscribe for symbol {platform_symbol}")
            return True
        
        # 取消订阅符号
        return await data_source.unsubscribe(platform_symbol)
    
    def set_price_update_callback(self, callback: Callable) -> None:
        """设置价格更新回调函数
        
        Args:
            callback: 价格更新回调函数，接收 TickerData 对象
        """
        self._price_update_callback = callback
        
        # 更新所有已注册数据源的回调函数
        for data_source in self._source_registry.values():
            data_source.set_price_update_callback(self._on_price_update)
    
    def _on_price_update(self, ticker_data: TickerData) -> None:
        """处理来自数据源的价格更新
        
        Args:
            ticker_data: TickerData 对象，包含价格更新信息
        """
        if self._price_update_callback:
            try:
                return self._price_update_callback(ticker_data)
            except Exception as e:
                logger.error(f"Error in price update callback: {e}")
        return None

    @property
    def data_sources(self) -> List[DataSource]:
        """获取所有注册的数据源列表
        
        Returns:
            数据源实例列表，按注册顺序排列
        """
        return list(self._source_registry.values())
    
    def get_data_source(self, source_type: str) -> Optional[DataSource]:
        """根据数据源类型获取数据源实例
        
        Args:
            source_type: 数据源类型标识
            
        Returns:
            数据源实例，如果未找到则返回None
        """
        return self._source_registry.get(source_type)
    
    def get_connected_data_sources(self) -> List[DataSource]:
        """获取所有已连接的数据源列表
        
        Returns:
            已连接的数据源实例列表
        """
        return [ds for ds in self._source_registry.values() if ds.connected]
    
    def get_supported_symbols_by_source(self) -> dict:
        """获取每个数据源支持的符号列表
        
        Returns:
            字典，数据源类型 -> 支持的平台符号集合
        """
        result = {}
        for source_type, data_source in self._source_registry.items():
            result[source_type] = data_source.supported_symbols
        return result
    
    def get_all_supported_symbols(self) -> set:
        """获取所有数据源支持的符号集合
        
        Returns:
            所有支持的平台符号集合
        """
        all_symbols = set()
        for data_source in self._source_registry.values():
            all_symbols.update(data_source.supported_symbols)
        return all_symbols
