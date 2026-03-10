from abc import ABC, abstractmethod
from collections import defaultdict, deque
from decimal import Decimal
from typing import Set, Callable, Dict
from symbol_mapper import SymbolMapper
from binance_ws import TickerData
import logging

logger = logging.getLogger(__name__)


class DataSource(ABC):
    """数据源抽象基类
    
    定义统一的数据源接口，所有具体数据源都实现该接口。
    """

    def __init__(self, source_type: str):
        """初始化数据源
        
        Args:
            source_type: 数据源类型标识（如 'binance', 'tiingo'）
        """
        self._source_type = source_type
        self._symbol_mapper: SymbolMapper = self._create_symbol_mapper()
        self._supported_symbols: Set[str] = set()  # 支持的平台符号集合
        # 价格历史的精度缓存，为了投票出市场价格的精度究竟是多少位
        self._price_precision_cache: defaultdict[str, deque[int]] = \
            defaultdict(lambda: deque(maxlen=10))
        self._subscribed_source_symbols: Dict[str, Set[str]] = defaultdict(set)  # 存储数据源符号到平台符号的映射
        self._connected: bool = False

    def vote_price_precision(self, symbol: str, price: Decimal) -> int:
        """
        投票价格精度

        :param symbol:
        :param price:
        :return:
        """
        precision_deque = self._price_precision_cache[symbol]
        precision_deque.append(int(price.as_tuple().exponent))
        # 选取最小的精度值（即保留最高精度）
        return min(precision_deque)

    @abstractmethod
    def _create_symbol_mapper(self) -> SymbolMapper:
        """创建该数据源的符号映射器
        
        Returns:
            符号映射器实例
        """
        pass

    @abstractmethod
    async def connect(self) -> bool:
        """连接数据源
        
        Returns:
            连接是否成功
        """
        pass

    @abstractmethod
    async def disconnect(self) -> bool:
        """断开数据源连接
        
        Returns:
            断开连接是否成功
        """
        pass

    @abstractmethod
    async def subscribe(self, platform_symbol: str) -> bool:
        """订阅指定品种
        
        Args:
            platform_symbol: 平台符号（如 BTC/TAKER、BTCUSDT、XAUUSD）
            
        Returns:
            订阅是否成功
        """
        pass

    async def unsubscribe(self, platform_symbol: str) -> bool:
        """取消订阅指定平台符号

        Args:
            platform_symbol: 平台符号（如 XAU/TAKER、XAUUSD）

        Returns:
            取消订阅是否成功
        """
        if not self._connected:
            logger.error("Cannot unsubscribe: Source WebSocket not connected")
            return False

        try:
            source_symbol = self.symbol_mapper.to_data_source_symbol(platform_symbol)
            # 检查是否已经订阅
            if source_symbol not in self._subscribed_source_symbols.keys():
                logger.debug(f"Not subscribed to {platform_symbol} on Source")
                return True
            # 从已订阅列表中移除
            if platform_symbol in self._subscribed_source_symbols[source_symbol]:
                self._subscribed_source_symbols[source_symbol].remove(platform_symbol)
            # 如果已订阅列表为空，则删除
            if len(self._subscribed_source_symbols[source_symbol]) == 0:
                del self._subscribed_source_symbols[source_symbol]
                # 发送取消订阅请求
                result = await self._unsubscribe_source_symbol(source_symbol)
                if result:
                    logger.info(f"Successfully unsubscribed from {platform_symbol} on {self.source_type}")
                else:
                    logger.error(f"Failed to unsubscribe from {platform_symbol} on {self.source_type}")
                return result
            return True
        except Exception as e:
            logger.error(f"Error unsubscribing from {platform_symbol} on Tiingo: {e}")
            return False

    @abstractmethod
    async def _unsubscribe_source_symbol(self, source_symbol: str) -> bool:
        """取消订阅指定数据源符号

        Args:
            source_symbol: 数据源符号（如 BTCUSDT、XAUUSD）
        """
        pass

    @abstractmethod
    async def load_supported_symbols(self) -> Set[str]:
        """加载该数据源支持的所有平台符号
        
        Returns:
            支持的平台符号集合
        """
        pass

    def supports_symbol(self, platform_symbol: str) -> bool:
        """判断该数据源是否支持指定平台符号
        
        Args:
            platform_symbol: 平台符号（如 BTC/TAKER）
            
        Returns:
            是否支持该符号
        """
        return platform_symbol in self._supported_symbols

    @property
    @abstractmethod
    def connected(self) -> bool:
        """检查是否已连接
        
        Returns:
            是否已连接
        """
        pass

    @property
    def symbol_mapper(self) -> SymbolMapper:
        """获取该数据源的符号映射器
        
        Returns:
            符号映射器实例
        """
        return self._symbol_mapper

    @property
    def supported_symbols(self) -> Set[str]:
        """获取该数据源支持的所有平台符号
        
        Returns:
            支持的平台符号集合
        """
        return self._supported_symbols

    @property
    def source_type(self) -> str:
        """获取数据源类型
        
        Returns:
            数据源类型标识
        """
        return self._source_type

    @abstractmethod
    def set_price_update_callback(self, callback: Callable) -> None:
        """设置价格更新回调函数
        
        Args:
            callback: 价格更新回调函数，接收 TickerData 对象
        """
        pass


from binance_data_source import BinanceDataSource
from tiingo_data_source import TiingoDataSource
from tradingview_data_source import TradingViewDataSource
