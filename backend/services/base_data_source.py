from abc import ABC, ABCMeta, abstractmethod
from decimal import Decimal
from datetime import datetime
from typing import Optional, List, Dict, Any


class DataSourceAPIError(Exception):
    """数据源 API 错误"""
    pass


class PriceDataUnavailableError(Exception):
    """价格数据不可用错误"""
    pass


class SingletonMeta(ABCMeta):
    _instances = {}

    def __call__(cls, *args, **kwargs):
        if cls not in cls._instances:
            cls._instances[cls] = super(SingletonMeta, cls).__call__(*args, **kwargs)
        return cls._instances[cls]


class BaseDataSource(ABC, metaclass=SingletonMeta):
    """数据源抽象基类
    
    定义统一的数据源操作接口，所有具体数据源都应实现该接口。
    """

    @abstractmethod
    async def get_current_price(self, source_symbol: str) -> Decimal:
        """获取当前价格
        基本不会使用这个方法
        Args:
            source_symbol: 数据源特定的符号格式
            
        Returns:
            当前价格
        """
        pass

    @abstractmethod
    async def get_prev_kline_close_price(self, source_symbol: str, interval: str, end_time: datetime) -> Decimal:
        """获取前一根 K 线收盘价
        
        Args:
            source_symbol: 数据源特定的符号格式
            interval: K 线周期 （1m, 15m, 1h, 4h, 1d, 1w）
            end_time: 结束时间
            
        Returns:
            K 线收盘价
        """
        pass

    @abstractmethod
    async def get_klines(self, source_symbol: str, interval: str, limit: int = 500,
                         start_time: Optional[datetime] = None,
                         end_time: Optional[datetime] = None) -> List[Dict[str, Any]]:
        """获取 K 线数据列表
        
        Args:
            source_symbol: 数据源特定的符号格式
            interval: K 线周期
            limit: 返回的 K 线数量
            start_time: 开始时间
            end_time: 结束时间
            
        Returns:
            K 线数据列表
        """
        pass

    @abstractmethod
    def convert_symbol(self, platform_symbol: str) -> str:
        """将平台符号转换为数据源特定的符号格式
        仅作兼容历史，现在基本上平台符号和源符号是一样的
        Args:
            platform_symbol: 平台符号（如 BTC/TAKER、BTCUSDT、XAUUSD、EURUSDT）

        Returns:
            数据源特定的符号格式
        """
        pass

    @abstractmethod
    async def supports_symbol(self, source_symbol: str) -> bool:
        """判断数据源是否支持该平台符号
        
        Args:
            source_symbol: 数据源特定的符号格式
        Returns:
            是否支持该符号
        """
        pass

    @property
    @abstractmethod
    def source_type(self) -> str:
        """获取数据源类型标识
        
        Returns:
            数据源类型标识（如 "binance", "tiingo"）
        """
        pass

    @abstractmethod
    async def close(self):
        """关闭 HTTP 客户端"""
        pass


# 注意：具体服务实现类（如 BinanceService、TiingoService、TradingViewService）
# 将由各自模块自行导出，不在此处导入以避免循环依赖

if __name__ == '__main__':
    class TestDataSource(BaseDataSource):
        async def get_kline_close_price(self, source_symbol: str, interval: str, end_time: datetime) -> Decimal:
            pass

        async def get_current_price(self, source_symbol: str) -> Decimal:
            pass

        async def get_klines(self, source_symbol: str, interval: str, limit: int = 500,
                             start_time: Optional[datetime] = None,
                             end_time: Optional[datetime] = None) -> List[Dict[str, Any]]:
            pass

        def convert_symbol(self, platform_symbol: str) -> str:
            pass

        async def supports_symbol(self, source_symbol: str) -> bool:
            pass

        @property
        def source_type(self) -> str:
            return "test"

        async def close(self):
            pass


    test_data_source = TestDataSource()
    test_data_source1 = TestDataSource()
    assert test_data_source is test_data_source1
