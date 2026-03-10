import logging
from typing import Set, Callable
from data_source import DataSource
from binance_ws import BinanceWebSocketManager, BinanceSymbolMapper, TickerData
from config import settings

logger = logging.getLogger(__name__)


class BinanceDataSource(DataSource):
    """
    币安数据源类
    
    基于BinanceWebSocketManager实现DataSource接口，处理币安实时行情数据。
    """

    def __init__(self):
        """初始化币安数据源
        """
        super().__init__(source_type="binance")
        self._ws_manager: BinanceWebSocketManager = None
        self._price_update_callback: Callable = None

    @property
    def _connected(self):
        return self._ws_manager and self._ws_manager.connected

    @_connected.setter
    def _connected(self, value: bool):
        """_connected 的 setter

        注意：由于 connected 状态由 _ws_manager 决定，这里不需要实际存储值。
        这个 setter 主要是为了兼容父类的初始化，避免 "can't set attribute" 错误。
        """
        # 可以选择记录日志，或者什么都不做
        # 实际的连接状态由 _ws_manager.connected 决定
        logger.debug(f"Attempted to set _connected to {value}, but actual state is determined by _ws_manager")

    def _create_symbol_mapper(self) -> BinanceSymbolMapper:
        """创建币安符号映射器
        
        Returns:
            币安符号映射器实例
        """
        return BinanceSymbolMapper()

    async def connect(self) -> bool:
        """连接币安WebSocket数据源
        
        Returns:
            连接是否成功
        """
        try:
            # 创建WebSocket管理器实例
            self._ws_manager = BinanceWebSocketManager(
                on_price_update=self._on_price_update,
                ws_url=settings.BINANCE_WS_URL,
                base_reconnect_delay=settings.BINANCE_WS_RECONNECT_DELAY,
                max_reconnect_delay=settings.BINANCE_WS_MAX_RECONNECT_DELAY,
                max_retries=settings.BINANCE_WS_MAX_RETRIES,
                subscribed_source_symbols=self._subscribed_source_symbols
            )

            # 连接到WebSocket
            await self._ws_manager.connect()

            # 加载支持的符号
            self._supported_symbols = await self.load_supported_symbols()

            logger.info(
                f"Binance data source connected successfully. Supported symbols: {len(self._supported_symbols)}")
            if self._ws_manager and not self._ws_manager.connected:
                logger.warning(f"_ws_manager.connected is False after connect()")
            return self._connected
        except Exception as e:
            logger.error(f"Failed to connect to Binance data source: {e}")
            return False

    async def disconnect(self) -> bool:
        """断开币安WebSocket数据源连接
        
        Returns:
            断开连接是否成功
        """
        try:
            if self._ws_manager:
                await self._ws_manager.disconnect()
                logger.info("Binance data source disconnected successfully")
                self._subscribed_source_symbols.clear()
                return not self._connected
            return True
        except Exception as e:
            logger.error(f"Failed to disconnect from Binance data source: {e}")
            return False

    async def subscribe(self, platform_symbol: str) -> bool:
        """订阅指定平台符号
        
        Args:
            platform_symbol: 平台符号（如 BTC/TAKER、BTCUSDT、XAUUSD）
            
        Returns:
            订阅是否成功
        """
        if not self._ws_manager or not self._ws_manager.connected:
            logger.error("Cannot subscribe: Binance WebSocket not connected")
            return False

        try:
            result = await self._ws_manager.subscribe(platform_symbol)
            if result:
                logger.info(f"Successfully subscribed to {platform_symbol} on Binance")

                binance_symbol = BinanceSymbolMapper().to_data_source_symbol(platform_symbol)
                self._subscribed_source_symbols[binance_symbol].add(platform_symbol)
            else:
                logger.error(f"Failed to subscribe to {platform_symbol} on Binance")
            return result
        except Exception as e:
            logger.error(f"Error subscribing to {platform_symbol} on Binance: {e}")
            return False

    async def _unsubscribe_source_symbol(self, source_symbol: str) -> bool:
        """取消订阅指定数据源符号

        Args:
            source_symbol: 数据源符号（如 BTCUSDT）

        Returns:
            取消订阅是否成功
        """
        result = await self._ws_manager.unsubscribe(source_symbol)
        return result

    async def load_supported_symbols(self) -> Set[str]:
        """加载币安支持的所有平台符号
        
        通过调用币安 API 获取支持的交易对列表，转换为平台符号。
        
        Returns:
            支持的平台符号集合
        """
        try:
            # 使用WebSocket管理器中的校准器加载交易所信息
            if not self._ws_manager:
                # 如果WebSocket管理器尚未创建，创建一个临时实例来加载支持的符号
                temp_manager = BinanceWebSocketManager()
                await temp_manager.calibrator.load_exchange_info()
                supported_binance_symbols = temp_manager.calibrator._precision_cache.keys()
            else:
                await self._ws_manager.calibrator.load_exchange_info()
                supported_binance_symbols = self._ws_manager.calibrator._precision_cache.keys()

            # 转换为平台符号
            supported_platform_symbols = set()
            for binance_symbol in supported_binance_symbols:
                try:
                    platform_symbol = self.symbol_mapper.to_classic_platform_symbol(binance_symbol)
                    supported_platform_symbols.add(platform_symbol)
                    supported_platform_symbols.add(binance_symbol.upper())  # 平台符号也包括币安的数据源符号
                except ValueError as e:
                    logger.warning(f"Failed to convert Binance symbol {binance_symbol} to platform symbol: {e}")
                    continue

            logger.info(f"Loaded {len(supported_platform_symbols)} supported platform symbols from Binance")
            return supported_platform_symbols
        except Exception as e:
            logger.error(f"Failed to load supported symbols from Binance: {e}")
            return set()

    @property
    def connected(self) -> bool:
        """检查是否已连接到币安WebSocket

        Returns:
            是否已连接
        """
        return self._ws_manager is not None and self._ws_manager.connected

    @property
    def subscribed_symbols(self) -> Set[str]:
        """获取已订阅的平台符号集合

        Returns:
            已订阅的平台符号集合
        """
        subscribed = set()
        for platform_symbols in self._subscribed_source_symbols.values():
            subscribed.update(platform_symbols)
        return subscribed

    def set_price_update_callback(self, callback: Callable) -> None:
        """设置价格更新回调函数
        
        Args:
            callback: 价格更新回调函数，接收 TickerData 对象
        """
        self._price_update_callback = callback

    def _on_price_update(self, ticker_data: TickerData) -> None:
        """处理价格更新
        
        Args:
            ticker_data: 原始 TickerData 对象
        """
        # 添加数据源类型标识
        ticker_data.source_type = self._source_type
        # 精度投票
        ticker_data.precision = self.vote_price_precision(ticker_data.symbol, ticker_data.price)
        # 调用回调函数
        if self._price_update_callback:
            try:
                return self._price_update_callback(ticker_data)
            except Exception as e:
                logger.error(f"Error in price update callback: {e}")
        return None
