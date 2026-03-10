"""
Tests for DataSourceManager

测试数据源管理器的核心功能：
- 数据源注册和注销
- 连接和断开所有数据源
- 根据符号选择合适的数据源
- 订阅和取消订阅
- 价格更新回调
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from decimal import Decimal
from datetime import datetime, timezone

from data_source_manager import DataSourceManager
from data_source import DataSource, TickerData


class MockDataSource(DataSource):
    """用于测试的模拟数据源"""
    
    def __init__(self, source_type: str = "mock"):
        self._source_type = source_type
        self._connected = False
        self._subscribed_symbols = set()
        self._supported_symbols = set()
        self._price_update_callback = None
    
    def _create_symbol_mapper(self):
        return MagicMock()
    
    async def connect(self) -> bool:
        self._connected = True
        return True
    
    async def disconnect(self) -> bool:
        self._connected = False
        return True
    
    async def subscribe(self, platform_symbol: str) -> bool:
        self._subscribed_symbols.add(platform_symbol)
        return True
    
    async def unsubscribe(self, platform_symbol: str) -> bool:
        self._subscribed_symbols.discard(platform_symbol)
        return True

    async def _unsubscribe_source_symbol(self, source_symbol: str) -> bool:
        """取消订阅指定数据源符号"""
        return True

    async def load_supported_symbols(self) -> set:
        return self._supported_symbols
    
    @property
    def connected(self) -> bool:
        return self._connected
    
    @property
    def subscribed_symbols(self) -> set:
        return self._subscribed_symbols.copy()
    
    @property
    def source_type(self) -> str:
        return self._source_type
    
    def set_price_update_callback(self, callback):
        self._price_update_callback = callback
    
    def supports_symbol(self, platform_symbol: str) -> bool:
        return platform_symbol in self._supported_symbols


class TestDataSourceManagerRegistration:
    """数据源注册测试"""
    
    def test_register_data_source(self):
        """测试注册数据源"""
        manager = DataSourceManager()
        mock_source = MockDataSource("binance")
        
        manager.register_data_source("binance", mock_source)
        
        assert len(manager.data_sources) == 1
        assert manager.get_data_source("binance") == mock_source
    
    def test_register_multiple_data_sources(self):
        """测试注册多个数据源"""
        manager = DataSourceManager()
        binance_source = MockDataSource("binance")
        tiingo_source = MockDataSource("tiingo")
        
        manager.register_data_source("binance", binance_source)
        manager.register_data_source("tiingo", tiingo_source)
        
        assert len(manager.data_sources) == 2
        assert manager.get_data_source("binance") == binance_source
        assert manager.get_data_source("tiingo") == tiingo_source
    
    def test_register_duplicate_data_source(self):
        """测试重复注册同一数据源类型"""
        manager = DataSourceManager()
        source1 = MockDataSource("binance")
        source2 = MockDataSource("binance")
        
        manager.register_data_source("binance", source1)
        manager.register_data_source("binance", source2)  # 应该被忽略
        
        assert len(manager.data_sources) == 1
        assert manager.get_data_source("binance") == source1
    
    def test_unregister_data_source(self):
        """测试注销数据源"""
        manager = DataSourceManager()
        mock_source = MockDataSource("binance")
        
        manager.register_data_source("binance", mock_source)
        result = manager.unregister_data_source("binance")
        
        assert result is True
        assert len(manager.data_sources) == 0
        assert manager.get_data_source("binance") is None
    
    def test_unregister_nonexistent_data_source(self):
        """测试注销不存在的数据源"""
        manager = DataSourceManager()
        
        result = manager.unregister_data_source("nonexistent")
        
        assert result is False


class TestDataSourceManagerConnection:
    """数据源连接测试"""
    
    @pytest.mark.asyncio
    async def test_connect_all_success(self):
        """测试成功连接所有数据源"""
        manager = DataSourceManager()
        binance_source = MockDataSource("binance")
        tiingo_source = MockDataSource("tiingo")
        
        manager.register_data_source("binance", binance_source)
        manager.register_data_source("tiingo", tiingo_source)
        
        result = await manager.connect_all()
        
        assert result is True
        assert binance_source.connected is True
        assert tiingo_source.connected is True
    
    @pytest.mark.asyncio
    async def test_connect_all_partial_failure(self):
        """测试部分数据源连接失败"""
        manager = DataSourceManager()
        binance_source = MockDataSource("binance")
        tiingo_source = MockDataSource("tiingo")
        
        # 模拟 tiingo 连接失败
        async def fail_connect():
            return False
        tiingo_source.connect = fail_connect
        
        manager.register_data_source("binance", binance_source)
        manager.register_data_source("tiingo", tiingo_source)
        
        result = await manager.connect_all()
        
        assert result is False
        assert binance_source.connected is True
    
    @pytest.mark.asyncio
    async def test_disconnect_all(self):
        """测试断开所有数据源连接"""
        manager = DataSourceManager()
        binance_source = MockDataSource("binance")
        tiingo_source = MockDataSource("tiingo")
        
        manager.register_data_source("binance", binance_source)
        manager.register_data_source("tiingo", tiingo_source)
        
        await manager.connect_all()
        result = await manager.disconnect_all()
        
        assert result is True
        assert binance_source.connected is False
        assert tiingo_source.connected is False
    
    def test_get_connected_data_sources(self):
        """测试获取已连接的数据源列表"""
        manager = DataSourceManager()
        binance_source = MockDataSource("binance")
        tiingo_source = MockDataSource("tiingo")
        
        binance_source._connected = True
        tiingo_source._connected = False
        
        manager.register_data_source("binance", binance_source)
        manager.register_data_source("tiingo", tiingo_source)
        
        connected = manager.get_connected_data_sources()
        
        assert len(connected) == 1
        assert binance_source in connected


class TestDataSourceManagerSymbolSelection:
    """数据源符号选择测试"""
    
    def test_get_suitable_data_source_by_support(self):
        """测试根据符号支持选择数据源"""
        manager = DataSourceManager()
        binance_source = MockDataSource("binance")
        tiingo_source = MockDataSource("tiingo")
        
        binance_source._supported_symbols = {"BTC/TAKER", "ETH/TAKER"}
        tiingo_source._supported_symbols = {"XAU/TAKER", "XAG/TAKER"}
        
        manager.register_data_source("binance", binance_source)
        manager.register_data_source("tiingo", tiingo_source)
        
        # BTC/TAKER 应该选择 binance
        result = manager.get_suitable_data_source("BTC/TAKER")
        assert result == binance_source
        
        # XAU/TAKER 应该选择 tiingo
        result = manager.get_suitable_data_source("XAU/TAKER")
        assert result == tiingo_source
    
    def test_get_suitable_data_source_fallback(self):
        """测试没有数据源支持时返回最后一个数据源"""
        manager = DataSourceManager()
        binance_source = MockDataSource("binance")
        tiingo_source = MockDataSource("tiingo")
        
        binance_source._supported_symbols = {"BTC/TAKER"}
        tiingo_source._supported_symbols = {"XAU/TAKER"}
        
        manager.register_data_source("binance", binance_source)
        manager.register_data_source("tiingo", tiingo_source)
        
        # UNKNOWN/TAKER 没有数据源支持，应该返回最后一个
        result = manager.get_suitable_data_source("UNKNOWN/TAKER")
        assert result == tiingo_source
    
    def test_get_suitable_data_source_no_sources(self):
        """测试没有注册数据源时返回 None"""
        manager = DataSourceManager()
        
        result = manager.get_suitable_data_source("BTC/TAKER")
        
        assert result is None
    
    def test_get_all_supported_symbols(self):
        """测试获取所有支持的符号"""
        manager = DataSourceManager()
        binance_source = MockDataSource("binance")
        tiingo_source = MockDataSource("tiingo")
        
        binance_source._supported_symbols = {"BTC/TAKER", "ETH/TAKER"}
        tiingo_source._supported_symbols = {"XAU/TAKER", "ETH/TAKER"}  # ETH/TAKER 重复
        
        manager.register_data_source("binance", binance_source)
        manager.register_data_source("tiingo", tiingo_source)
        
        all_symbols = manager.get_all_supported_symbols()
        
        assert all_symbols == {"BTC/TAKER", "ETH/TAKER", "XAU/TAKER"}
    
    @patch('data_source_manager.settings')
    def test_get_suitable_data_source_with_manual_mapping(self, mock_settings):
        """测试使用手动数据源映射选择数据源"""
        # 设置手动映射配置
        mock_settings.MANUAL_MARKET_DATASOURCE_MAPPING = {
            "BTC/TAKER": "tiingo",  # 强制使用tiingo而不是binance
            "XAU/TAKER": "binance"   # 强制使用binance而不是tiingo
        }
        
        manager = DataSourceManager()
        binance_source = MockDataSource("binance")
        tiingo_source = MockDataSource("tiingo")
        
        # 两个数据源都支持所有符号，用于测试手动映射优先
        binance_source._supported_symbols = {"BTC/TAKER", "XAU/TAKER"}
        tiingo_source._supported_symbols = {"BTC/TAKER", "XAU/TAKER"}
        
        manager.register_data_source("binance", binance_source)
        manager.register_data_source("tiingo", tiingo_source)
        
        # BTC/TAKER 应该选择手动配置的 tiingo
        result = manager.get_suitable_data_source("BTC/TAKER")
        assert result == tiingo_source
        
        # XAU/TAKER 应该选择手动配置的 binance
        result = manager.get_suitable_data_source("XAU/TAKER")
        assert result == binance_source
    
    @patch('data_source_manager.settings')
    def test_get_suitable_data_source_manual_mapping_fallback(self, mock_settings):
        """测试手动数据源映射不支持时回退到自动选择"""
        # 设置手动映射配置
        mock_settings.MANUAL_MARKET_DATASOURCE_MAPPING = {
            "BTC/TAKER": "nonexistent",  # 不存在的数据源类型
            "ETH/TAKER": "tiingo"        # tiingo不支持ETH/TAKER
        }
        
        manager = DataSourceManager()
        binance_source = MockDataSource("binance")
        tiingo_source = MockDataSource("tiingo")
        
        binance_source._supported_symbols = {"BTC/TAKER", "ETH/TAKER"}
        tiingo_source._supported_symbols = {"XAU/TAKER"}
        
        manager.register_data_source("binance", binance_source)
        manager.register_data_source("tiingo", tiingo_source)
        
        # BTC/TAKER 应该回退到 binance（手动配置的数据源不存在）
        result = manager.get_suitable_data_source("BTC/TAKER")
        assert result == binance_source
        
        # ETH/TAKER 应该回退到 binance（tiingo不支持）
        result = manager.get_suitable_data_source("ETH/TAKER")
        assert result == binance_source


class TestDataSourceManagerSubscription:
    """数据源订阅测试"""
    
    @pytest.mark.asyncio
    async def test_subscribe_success(self):
        """测试成功订阅"""
        manager = DataSourceManager()
        binance_source = MockDataSource("binance")
        binance_source._connected = True
        binance_source._supported_symbols = {"BTC/TAKER"}
        
        manager.register_data_source("binance", binance_source)
        
        result = await manager.subscribe("BTC/TAKER")
        
        assert result is True
        assert "BTC/TAKER" in binance_source.subscribed_symbols
    
    @pytest.mark.asyncio
    async def test_subscribe_auto_connect(self):
        """测试订阅时自动连接数据源"""
        manager = DataSourceManager()
        binance_source = MockDataSource("binance")
        binance_source._supported_symbols = {"BTC/TAKER"}
        
        manager.register_data_source("binance", binance_source)
        
        result = await manager.subscribe("BTC/TAKER")
        
        assert result is True
        assert binance_source.connected is True
    
    @pytest.mark.asyncio
    async def test_unsubscribe_success(self):
        """测试成功取消订阅"""
        manager = DataSourceManager()
        binance_source = MockDataSource("binance")
        binance_source._connected = True
        binance_source._supported_symbols = {"BTC/TAKER"}
        binance_source._subscribed_symbols = {"BTC/TAKER"}
        
        manager.register_data_source("binance", binance_source)
        
        result = await manager.unsubscribe("BTC/TAKER")
        
        assert result is True
        assert "BTC/TAKER" not in binance_source.subscribed_symbols


class TestDataSourceManagerCallback:
    """数据源回调测试"""
    
    def test_set_price_update_callback(self):
        """测试设置价格更新回调"""
        manager = DataSourceManager()
        binance_source = MockDataSource("binance")
        
        manager.register_data_source("binance", binance_source)
        
        callback = MagicMock()
        manager.set_price_update_callback(callback)
        
        assert manager._price_update_callback == callback
    
    def test_price_update_callback_invoked(self):
        """测试价格更新回调被调用"""
        manager = DataSourceManager()
        callback = MagicMock()
        manager.set_price_update_callback(callback)
        
        ticker_data = TickerData(
            symbol="BTCUSDT",
            platform_symbol="BTC/TAKER",
            price=Decimal("95000.00"),
            timestamp=datetime.now(timezone.utc)
        )
        
        manager._on_price_update(ticker_data)
        
        callback.assert_called_once_with(ticker_data)
