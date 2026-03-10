"""
Tests for DataSource base class

测试数据源抽象基类的功能：
- 价格精度投票机制
- 符号支持检查
- 属性访问
"""

import pytest
from decimal import Decimal
from unittest.mock import MagicMock

from data_source import DataSource


class ConcreteDataSource(DataSource):
    """用于测试的具体数据源实现"""
    
    def __init__(self, source_type: str = "test"):
        super().__init__(source_type)
        self._connected = False
        self._subscribed = set()
    
    def _create_symbol_mapper(self):
        return MagicMock()
    
    async def connect(self) -> bool:
        self._connected = True
        return True
    
    async def disconnect(self) -> bool:
        self._connected = False
        return True
    
    async def subscribe(self, platform_symbol: str) -> bool:
        self._subscribed.add(platform_symbol)
        return True
    
    async def unsubscribe(self, platform_symbol: str) -> bool:
        self._subscribed.discard(platform_symbol)
        return True

    async def _unsubscribe_source_symbol(self, source_symbol: str) -> bool:
        """取消订阅指定数据源符号"""
        return True

    async def load_supported_symbols(self) -> set:
        return {"BTC/TAKER", "ETH/TAKER"}
    
    @property
    def connected(self) -> bool:
        return self._connected
    
    @property
    def subscribed_symbols(self) -> set:
        return self._subscribed.copy()
    
    def set_price_update_callback(self, callback):
        pass


class TestDataSourcePrecisionVoting:
    """价格精度投票测试"""
    
    def test_vote_price_precision_two_decimals(self):
        """测试 2 位小数精度投票"""
        source = ConcreteDataSource()
        
        # 投票多次 2 位小数
        source.vote_price_precision("BTC/TAKER", Decimal("95000.12"))
        source.vote_price_precision("BTC/TAKER", Decimal("95001.34"))
        source.vote_price_precision("BTC/TAKER", Decimal("95002.56"))
        
        # 最终精度应该是 -2
        result = source.vote_price_precision("BTC/TAKER", Decimal("95003.78"))
        assert result == -2
    
    def test_vote_price_precision_mixed_decimals(self):
        """测试混合小数位数投票 - 应选取最小的精度值（即最高精度）"""
        source = ConcreteDataSource()
        
        # 投票 2 位小数 3 次
        source.vote_price_precision("ETH/TAKER", Decimal("3000.12"))
        source.vote_price_precision("ETH/TAKER", Decimal("3001.34"))
        source.vote_price_precision("ETH/TAKER", Decimal("3002.56"))
        
        # 投票 4 位小数 2 次
        source.vote_price_precision("ETH/TAKER", Decimal("3003.1234"))
        source.vote_price_precision("ETH/TAKER", Decimal("3004.5678"))
        
        # 最终精度应该是 -4（最小的精度值，即保留最高精度）
        result = source.vote_price_precision("ETH/TAKER", Decimal("3005.90"))
        assert result == -4
    
    def test_vote_price_precision_integer(self):
        """测试整数价格精度投票"""
        source = ConcreteDataSource()

        source.vote_price_precision("TEST/TAKER", Decimal("100"))
        source.vote_price_precision("TEST/TAKER", Decimal("101"))
        
        result = source.vote_price_precision("TEST/TAKER", Decimal("102"))
        assert result == 0
    
    def test_vote_price_precision_high_precision(self):
        """测试高精度价格投票"""
        source = ConcreteDataSource()

        source.vote_price_precision("SHIB/TAKER", Decimal("0.00001234"))
        source.vote_price_precision("SHIB/TAKER", Decimal("0.00001235"))
        source.vote_price_precision("SHIB/TAKER", Decimal("0.00001236"))
        
        result = source.vote_price_precision("SHIB/TAKER", Decimal("0.00001237"))
        assert result == -8
    
    def test_vote_price_precision_window_sliding(self):
        """测试价格精度投票的滑动窗口机制（只保留最近10次）"""
        source = ConcreteDataSource()
        symbol = "BTC/TAKER"
        
        # 1. 投票 10 次 2位小数，窗口填满 -2
        for _ in range(10):
            source.vote_price_precision(symbol, Decimal("100.00"))
            
        # 2. 投票 1 次 3位小数，由于采用 min()，结果立即变为 -3
        result = source.vote_price_precision(symbol, Decimal("100.000"))
        assert result == -3
        
        # 3. 继续投票 10 次 1位小数，窗口逐渐被 -1 填满
        # 窗口当前状态：[-2, -2, -2, -2, -2, -2, -2, -2, -2, -3]
        # 再投 9 次 -1，-3 仍在窗口中（在最左侧）
        for _ in range(9):
            assert source.vote_price_precision(symbol, Decimal("100.0")) == -3
            
        # 第 10 次投 -1，-3 被移出窗口，结果变为 -1
        result = source.vote_price_precision(symbol, Decimal("100.0"))
        assert result == -1

    def test_vote_price_precision_different_symbols(self):
        """测试不同符号独立投票"""
        source = ConcreteDataSource()
        
        # BTC 投票 2 位小数
        source.vote_price_precision("BTC/TAKER", Decimal("95000.12"))
        source.vote_price_precision("BTC/TAKER", Decimal("95001.34"))
        
        # ETH 投票 4 位小数
        source.vote_price_precision("ETH/TAKER", Decimal("3000.1234"))
        source.vote_price_precision("ETH/TAKER", Decimal("3001.5678"))
        
        btc_precision = source.vote_price_precision("BTC/TAKER", Decimal("95002.56"))
        eth_precision = source.vote_price_precision("ETH/TAKER", Decimal("3002.9012"))
        
        assert btc_precision == -2
        assert eth_precision == -4


class TestDataSourceSymbolSupport:
    """符号支持检查测试"""
    
    def test_supports_symbol_true(self):
        """测试支持的符号返回 True"""
        source = ConcreteDataSource()
        source._supported_symbols = {"BTC/TAKER", "ETH/TAKER"}
        
        assert source.supports_symbol("BTC/TAKER") is True
        assert source.supports_symbol("ETH/TAKER") is True
    
    def test_supports_symbol_false(self):
        """测试不支持的符号返回 False"""
        source = ConcreteDataSource()
        source._supported_symbols = {"BTC/TAKER", "ETH/TAKER"}
        
        assert source.supports_symbol("XAU/TAKER") is False
        assert source.supports_symbol("UNKNOWN/TAKER") is False


class TestDataSourceProperties:
    """数据源属性测试"""
    
    def test_source_type(self):
        """测试数据源类型属性"""
        source = ConcreteDataSource("binance")
        assert source.source_type == "binance"
    
    def test_symbol_mapper(self):
        """测试符号映射器属性"""
        source = ConcreteDataSource()
        assert source.symbol_mapper is not None
    
    def test_supported_symbols(self):
        """测试支持的符号属性"""
        source = ConcreteDataSource()
        source._supported_symbols = {"BTC/TAKER", "ETH/TAKER"}
        
        assert source.supported_symbols == {"BTC/TAKER", "ETH/TAKER"}


class TestDataSourceAsync:
    """数据源异步方法测试"""
    
    @pytest.mark.asyncio
    async def test_connect(self):
        """测试连接方法"""
        source = ConcreteDataSource()
        
        result = await source.connect()
        
        assert result is True
        assert source.connected is True
    
    @pytest.mark.asyncio
    async def test_disconnect(self):
        """测试断开连接方法"""
        source = ConcreteDataSource()
        await source.connect()
        
        result = await source.disconnect()
        
        assert result is True
        assert source.connected is False
    
    @pytest.mark.asyncio
    async def test_subscribe(self):
        """测试订阅方法"""
        source = ConcreteDataSource()
        
        result = await source.subscribe("BTC/TAKER")
        
        assert result is True
        assert "BTC/TAKER" in source.subscribed_symbols
    
    @pytest.mark.asyncio
    async def test_unsubscribe(self):
        """测试取消订阅方法"""
        source = ConcreteDataSource()
        await source.subscribe("BTC/TAKER")
        
        result = await source.unsubscribe("BTC/TAKER")
        
        assert result is True
        assert "BTC/TAKER" not in source.subscribed_symbols
    
    @pytest.mark.asyncio
    async def test_load_supported_symbols(self):
        """测试加载支持的符号"""
        source = ConcreteDataSource()
        
        symbols = await source.load_supported_symbols()
        
        assert "BTC/TAKER" in symbols
        assert "ETH/TAKER" in symbols
