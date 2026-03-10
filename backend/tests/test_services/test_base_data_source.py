"""
数据源基类测试模块

测试 BaseDataSource 抽象基类和单例模式
"""
import pytest
from decimal import Decimal
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any

from services.base_data_source import (
    BaseDataSource,
    SingletonMeta,
    DataSourceAPIError,
    PriceDataUnavailableError
)


class TestDataSourceExceptions:
    """数据源异常测试"""

    def test_data_source_api_error(self):
        """测试 DataSourceAPIError 异常"""
        error = DataSourceAPIError("API call failed")
        assert str(error) == "API call failed"
        assert isinstance(error, Exception)

    def test_price_data_unavailable_error(self):
        """测试 PriceDataUnavailableError 异常"""
        error = PriceDataUnavailableError("Price not found")
        assert str(error) == "Price not found"
        assert isinstance(error, Exception)


class TestSingletonMeta:
    """单例元类测试"""

    def test_singleton_creates_single_instance(self):
        """测试单例模式只创建一个实例"""
        # 创建一个测试用的具体数据源类
        class TestDataSource(BaseDataSource):
            async def get_current_price(self, source_symbol: str) -> Decimal:
                return Decimal("100.0")

            async def get_prev_kline_close_price(self, source_symbol: str, interval: str, end_time: datetime) -> Decimal:
                return Decimal("100.0")

            async def get_klines(self, source_symbol: str, interval: str, limit: int = 500,
                                 start_time: Optional[datetime] = None,
                                 end_time: Optional[datetime] = None) -> List[Dict[str, Any]]:
                return []

            def convert_symbol(self, platform_symbol: str) -> str:
                return platform_symbol

            async def supports_symbol(self, source_symbol: str) -> bool:
                return True

            @property
            def source_type(self) -> str:
                return "test"

            async def close(self):
                pass

        # 创建两个实例，应该是同一个对象
        instance1 = TestDataSource()
        instance2 = TestDataSource()
        
        assert instance1 is instance2

    def test_different_classes_have_different_instances(self):
        """测试不同类有不同的单例实例"""
        class TestDataSourceA(BaseDataSource):
            async def get_current_price(self, source_symbol: str) -> Decimal:
                return Decimal("100.0")

            async def get_prev_kline_close_price(self, source_symbol: str, interval: str, end_time: datetime) -> Decimal:
                return Decimal("100.0")

            async def get_klines(self, source_symbol: str, interval: str, limit: int = 500,
                                 start_time: Optional[datetime] = None,
                                 end_time: Optional[datetime] = None) -> List[Dict[str, Any]]:
                return []

            def convert_symbol(self, platform_symbol: str) -> str:
                return platform_symbol

            async def supports_symbol(self, source_symbol: str) -> bool:
                return True

            @property
            def source_type(self) -> str:
                return "test_a"

            async def close(self):
                pass

        class TestDataSourceB(BaseDataSource):
            async def get_current_price(self, source_symbol: str) -> Decimal:
                return Decimal("200.0")

            async def get_prev_kline_close_price(self, source_symbol: str, interval: str, end_time: datetime) -> Decimal:
                return Decimal("200.0")

            async def get_klines(self, source_symbol: str, interval: str, limit: int = 500,
                                 start_time: Optional[datetime] = None,
                                 end_time: Optional[datetime] = None) -> List[Dict[str, Any]]:
                return []

            def convert_symbol(self, platform_symbol: str) -> str:
                return platform_symbol

            async def supports_symbol(self, source_symbol: str) -> bool:
                return True

            @property
            def source_type(self) -> str:
                return "test_b"

            async def close(self):
                pass

        instance_a = TestDataSourceA()
        instance_b = TestDataSourceB()
        
        assert instance_a is not instance_b
        assert instance_a.source_type == "test_a"
        assert instance_b.source_type == "test_b"


class TestBaseDataSourceInterface:
    """BaseDataSource 接口测试"""

    def test_abstract_methods_must_be_implemented(self):
        """测试抽象方法必须被实现"""
        # 尝试创建一个没有实现所有抽象方法的子类应该失败
        with pytest.raises(TypeError):
            class IncompleteDataSource(BaseDataSource):
                pass
            
            IncompleteDataSource()

    def test_concrete_implementation_works(self):
        """测试具体实现可以正常工作"""
        class ConcreteDataSource(BaseDataSource):
            async def get_current_price(self, source_symbol: str) -> Decimal:
                return Decimal("50000.0")

            async def get_prev_kline_close_price(self, source_symbol: str, interval: str, end_time: datetime) -> Decimal:
                return Decimal("49500.0")

            async def get_klines(self, source_symbol: str, interval: str, limit: int = 500,
                                 start_time: Optional[datetime] = None,
                                 end_time: Optional[datetime] = None) -> List[Dict[str, Any]]:
                return [{"open": "50000", "close": "50100"}]

            def convert_symbol(self, platform_symbol: str) -> str:
                return platform_symbol.replace("/", "")

            async def supports_symbol(self, source_symbol: str) -> bool:
                return source_symbol.endswith("USDT")

            @property
            def source_type(self) -> str:
                return "concrete"

            async def close(self):
                pass

        source = ConcreteDataSource()
        
        assert source.source_type == "concrete"
        assert source.convert_symbol("BTC/USDT") == "BTCUSDT"

    @pytest.mark.asyncio
    async def test_async_methods_work(self):
        """测试异步方法可以正常工作"""
        class AsyncDataSource(BaseDataSource):
            async def get_current_price(self, source_symbol: str) -> Decimal:
                return Decimal("50000.0")

            async def get_prev_kline_close_price(self, source_symbol: str, interval: str, end_time: datetime) -> Decimal:
                return Decimal("49500.0")

            async def get_klines(self, source_symbol: str, interval: str, limit: int = 500,
                                 start_time: Optional[datetime] = None,
                                 end_time: Optional[datetime] = None) -> List[Dict[str, Any]]:
                return [{"open": "50000", "close": "50100"}]

            def convert_symbol(self, platform_symbol: str) -> str:
                return platform_symbol

            async def supports_symbol(self, source_symbol: str) -> bool:
                return True

            @property
            def source_type(self) -> str:
                return "async_test"

            async def close(self):
                pass

        source = AsyncDataSource()
        
        price = await source.get_current_price("BTCUSDT")
        assert price == Decimal("50000.0")
        
        kline_price = await source.get_prev_kline_close_price("BTCUSDT", "1h", datetime.now(timezone.utc))
        assert kline_price == Decimal("49500.0")
        
        klines = await source.get_klines("BTCUSDT", "1h", limit=10)
        assert len(klines) == 1
        
        supports = await source.supports_symbol("BTCUSDT")
        assert supports is True
        
        await source.close()


class TestBinanceServiceSingleton:
    """测试 BinanceService 单例模式"""

    def test_binance_service_is_singleton(self):
        """测试 BinanceService 是单例"""
        from services.binance_service import BinanceService
        
        service1 = BinanceService()
        service2 = BinanceService()
        
        assert service1 is service2

    def test_binance_service_source_type(self):
        """测试 BinanceService 数据源类型"""
        from services.binance_service import BinanceService
        
        service = BinanceService()
        assert service.source_type == "binance"


class TestTiingoServiceSingleton:
    """测试 TiingoService 单例模式"""

    def test_tiingo_service_is_singleton(self):
        """测试 TiingoService 是单例"""
        from services.tiingo_service import TiingoService
        
        service1 = TiingoService()
        service2 = TiingoService()
        
        assert service1 is service2

    def test_tiingo_service_source_type(self):
        """测试 TiingoService 数据源类型"""
        from services.tiingo_service import TiingoService
        
        service = TiingoService()
        assert service.source_type == "tiingo"
