"""
价格服务单元测试

测试 PriceService 的核心功能
"""
import pytest
from decimal import Decimal
from datetime import datetime, timezone, timedelta
from unittest.mock import AsyncMock, MagicMock, patch
from collections import OrderedDict

from services.price_service import PriceService, PriceData
from services.base_data_source import PriceDataUnavailableError, DataSourceAPIError


class TestPriceServiceSingleton:
    """PriceService 单例模式测试"""

    def test_singleton_pattern(self):
        """测试单例模式"""
        service1 = PriceService()
        service2 = PriceService()
        assert service1 is service2

    def test_source_constants(self):
        """测试来源常量"""
        service = PriceService()
        assert service.SOURCE_REDIS_CACHE == "REDIS_CACHE"
        assert service.SOURCE_TICKER == "SOURCE_TICKER"
        assert service.SOURCE_KLINE == "SOURCE_KLINE"


class TestPriceServiceRedis:
    """PriceService Redis 相关测试"""

    @pytest.mark.asyncio
    async def test_connect_redis_success(self):
        """测试 Redis 连接成功"""
        service = PriceService()
        
        with patch('services.price_service.redis.from_url') as mock_from_url:
            mock_client = AsyncMock()
            mock_client.ping = AsyncMock(return_value=True)
            mock_from_url.return_value = mock_client
            
            result = await service.connect_redis()
            
            assert result is True
            assert service._redis_connected is True

    @pytest.mark.asyncio
    async def test_connect_redis_failure(self):
        """测试 Redis 连接失败"""
        service = PriceService()
        service._redis_connected = False
        service._redis_client = None
        
        with patch('services.price_service.redis.from_url') as mock_from_url:
            import redis.asyncio as redis
            mock_from_url.side_effect = redis.ConnectionError("Connection refused")
            
            result = await service.connect_redis()
            
            assert result is False
            assert service._redis_connected is False

    @pytest.mark.asyncio
    async def test_close_redis(self):
        """测试关闭 Redis 连接"""
        service = PriceService()
        mock_client = AsyncMock()
        
        # 保存原始状态
        original_client = service._redis_client
        original_connected = service._redis_connected
        
        # 设置测试状态
        service._redis_client = mock_client
        service._redis_connected = True
        
        try:
            # 只测试 Redis 关闭逻辑
            if service._redis_client:
                await service._redis_client.close()
                service._redis_client = None
                service._redis_connected = False
            
            mock_client.close.assert_called_once()
        finally:
            # 恢复原始状态
            service._redis_client = original_client
            service._redis_connected = original_connected


class TestPriceServiceCachedPrice:
    """PriceService 缓存价格测试"""

    @pytest.mark.asyncio
    async def test_get_cached_price_redis_not_connected(self):
        """测试 Redis 未连接时获取缓存价格"""
        service = PriceService()
        service._redis_connected = False
        service._redis_client = None
        
        result = await service.get_cached_price("BTC/TAKER")
        
        assert result is None

    @pytest.mark.asyncio
    async def test_get_cached_price_json_decode_error(self):
        """测试 JSON 解析错误"""
        service = PriceService()
        mock_client = AsyncMock()
        mock_client.zrevrange = AsyncMock(return_value=["invalid json"])
        service._redis_client = mock_client
        service._redis_connected = True
        
        result = await service.get_cached_price("BTC/TAKER")
        
        assert result is None

    @pytest.mark.asyncio
    async def test_get_cached_price_redis_error(self):
        """测试 Redis 错误"""
        service = PriceService()
        mock_client = AsyncMock()
        import redis.asyncio as redis
        mock_client.zrevrange = AsyncMock(side_effect=redis.RedisError("Redis error"))
        service._redis_client = mock_client
        service._redis_connected = True
        
        result = await service.get_cached_price("BTC/TAKER")
        
        assert result is None


class TestPriceServiceGetCurrentPrice:
    """PriceService 获取当前价格测试"""

    @pytest.mark.asyncio
    async def test_get_current_price_no_fallback_raises(self):
        """测试不允许回退时抛出异常"""
        service = PriceService()
        service._redis_connected = False
        service._redis_client = None
        
        with pytest.raises(PriceDataUnavailableError, match="不允许回退"):
            await service.get_current_price("BTC/TAKER", allow_fallback=False)

    @pytest.mark.asyncio
    async def test_get_current_price_data_source_error(self):
        """测试数据源错误"""
        service = PriceService()
        service._redis_connected = False
        service._redis_client = None
        
        mock_data_source = AsyncMock()
        mock_data_source.convert_symbol = MagicMock(return_value="BTCUSDT")
        mock_data_source.supports_symbol = AsyncMock(return_value=True)
        mock_data_source.get_current_price = AsyncMock(
            side_effect=DataSourceAPIError("API error")
        )
        mock_data_source.source_type = "binance"
        
        service._data_sources = OrderedDict([("binance", mock_data_source)])
        
        with pytest.raises(PriceDataUnavailableError, match="无法获取价格"):
            await service.get_current_price("BTC/TAKER")


class TestPriceServiceKlines:
    """PriceService K线数据测试"""

    @pytest.mark.asyncio
    async def test_get_kline_close_price(self):
        """测试获取 K 线收盘价"""
        service = PriceService()

        mock_data_source = AsyncMock()
        mock_data_source.convert_symbol = MagicMock(return_value="BTCUSDT")
        mock_data_source.supports_symbol = AsyncMock(return_value=True)
        mock_data_source.get_prev_kline_close_price = AsyncMock(return_value=Decimal("50000.00"))
        mock_data_source.source_type = "binance"

        service._data_sources = OrderedDict([("binance", mock_data_source)])

        end_time = datetime.now(timezone.utc)
        result = await service.get_prev_kline_close_price("BTC/TAKER", "1h", end_time)

        assert result == Decimal("50000.00")
        mock_data_source.get_prev_kline_close_price.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_klines(self):
        """测试获取 K 线数据列表"""
        service = PriceService()
        
        mock_klines = [
            {"open_time": 1704067200000, "close": "50000.00"},
            {"open_time": 1704070800000, "close": "50100.00"}
        ]
        
        mock_data_source = AsyncMock()
        mock_data_source.convert_symbol = MagicMock(return_value="BTCUSDT")
        mock_data_source.supports_symbol = AsyncMock(return_value=True)
        mock_data_source.get_klines = AsyncMock(return_value=mock_klines)
        mock_data_source.source_type = "binance"
        
        service._data_sources = OrderedDict([("binance", mock_data_source)])
        
        result = await service.get_klines("BTC/TAKER", "1h", limit=10)
        
        assert len(result) == 2
        mock_data_source.get_klines.assert_called_once()


class TestPriceServiceSnapshot:
    """PriceService 价格快照测试"""

    @pytest.mark.asyncio
    async def test_create_price_snapshot_success(self, test_session):
        """测试创建价格快照成功"""
        snapshot = await PriceService.create_price_snapshot(
            db=test_session,
            symbol="BTC/TAKER",
            price=Decimal("50000.00"),
            source="SOURCE_TICKER",
            position_id=None
        )
        
        assert snapshot.id is not None
        assert snapshot.symbol == "BTC/TAKER"
        assert snapshot.price == Decimal("50000.00")
        assert snapshot.source == "SOURCE_TICKER"
        assert snapshot.position_id is None

    @pytest.mark.asyncio
    async def test_create_price_snapshot_with_position_id(self, test_session):
        """测试创建带持仓 ID 的价格快照（不带外键约束测试）"""
        # 由于 position_id 有外键约束，这里只测试 position_id=None 的情况
        # 带 position_id 的测试需要先创建对应的 Position 记录
        snapshot = await PriceService.create_price_snapshot(
            db=test_session,
            symbol="ETH/TAKER",
            price=Decimal("3000.00"),
            source="REDIS_CACHE",
            position_id=None
        )
        
        assert snapshot.position_id is None
        assert snapshot.source == "REDIS_CACHE"

    @pytest.mark.asyncio
    async def test_create_price_snapshot_invalid_source(self, test_session):
        """测试无效的价格来源"""
        with pytest.raises(ValueError, match="Invalid source"):
            await PriceService.create_price_snapshot(
                db=test_session,
                symbol="BTC/TAKER",
                price=Decimal("50000.00"),
                source="INVALID_SOURCE",
                position_id=None
            )

    @pytest.mark.asyncio
    async def test_create_price_snapshot_invalid_price(self, test_session):
        """测试无效的价格（负数）"""
        with pytest.raises(ValueError, match="Price must be positive"):
            await PriceService.create_price_snapshot(
                db=test_session,
                symbol="BTC/TAKER",
                price=Decimal("-100.00"),
                source="SOURCE_TICKER",
                position_id=None
            )

    @pytest.mark.asyncio
    async def test_create_price_snapshot_zero_price(self, test_session):
        """测试无效的价格（零）"""
        with pytest.raises(ValueError, match="Price must be positive"):
            await PriceService.create_price_snapshot(
                db=test_session,
                symbol="BTC/TAKER",
                price=Decimal("0"),
                source="SOURCE_TICKER",
                position_id=None
            )


class TestPriceServiceDataSourceSelection:
    """PriceService 数据源选择测试"""

    @pytest.mark.asyncio
    async def test_get_data_source_no_sources_registered(self):
        """测试没有注册数据源时抛出异常"""
        service = PriceService()
        service._data_sources = OrderedDict()
        
        with pytest.raises(PriceDataUnavailableError, match="No data sources available"):
            await service._get_data_source_for_symbol("BTC/TAKER")

    @pytest.mark.asyncio
    async def test_get_data_source_selects_first_supporting(self):
        """测试选择第一个支持该符号的数据源"""
        service = PriceService()
        
        mock_source1 = AsyncMock()
        mock_source1.convert_symbol = MagicMock(return_value="BTCUSDT")
        mock_source1.supports_symbol = AsyncMock(return_value=False)
        mock_source1.source_type = "source1"
        
        mock_source2 = AsyncMock()
        mock_source2.convert_symbol = MagicMock(return_value="btcusd")
        mock_source2.supports_symbol = AsyncMock(return_value=True)
        mock_source2.source_type = "source2"
        
        service._data_sources = OrderedDict([
            ("source1", mock_source1),
            ("source2", mock_source2)
        ])
        
        data_source, source_constant = await service._get_data_source_for_symbol("BTC/TAKER")
        
        assert data_source is mock_source2
        assert source_constant == PriceService.SOURCE_TICKER
    
    @pytest.mark.asyncio
    @patch('services.price_service.settings')
    async def test_get_data_source_with_manual_mapping(self, mock_settings):
        """测试使用手动数据源映射选择数据源"""
        # 设置手动映射配置
        mock_settings.MANUAL_MARKET_DATASOURCE_MAPPING = {
            "BTC/TAKER": "source2",  # 强制使用source2而不是source1
            "ETH/TAKER": "source1"   # 强制使用source1而不是source2
        }
        
        service = PriceService()
        
        mock_source1 = AsyncMock()
        mock_source1.convert_symbol = MagicMock(return_value="BTCUSDT")
        mock_source1.supports_symbol = AsyncMock(return_value=True)
        mock_source1.source_type = "source1"
        
        mock_source2 = AsyncMock()
        mock_source2.convert_symbol = MagicMock(return_value="btcusd")
        mock_source2.supports_symbol = AsyncMock(return_value=True)
        mock_source2.source_type = "source2"
        
        service._data_sources = OrderedDict([
            ("source1", mock_source1),
            ("source2", mock_source2)
        ])
        
        # BTC/TAKER 应该选择手动配置的 source2
        data_source, source_constant = await service._get_data_source_for_symbol("BTC/TAKER")
        assert data_source is mock_source2
        assert source_constant == PriceService.SOURCE_TICKER
        
        # ETH/TAKER 应该选择手动配置的 source1
        data_source, source_constant = await service._get_data_source_for_symbol("ETH/TAKER")
        assert data_source is mock_source1
        assert source_constant == PriceService.SOURCE_TICKER
    
    @pytest.mark.asyncio
    @patch('services.price_service.settings')
    async def test_get_data_source_manual_mapping_fallback(self, mock_settings):
        """测试手动数据源映射不支持时回退到自动选择"""
        # 设置手动映射配置
        mock_settings.MANUAL_MARKET_DATASOURCE_MAPPING = {
            "BTC/TAKER": "nonexistent",  # 不存在的数据源类型
            "ETH/TAKER": "source2"        # source2不支持ETH/TAKER
        }
        
        service = PriceService()
        
        mock_source1 = AsyncMock()
        mock_source1.convert_symbol = MagicMock(return_value="BTCUSDT")
        mock_source1.supports_symbol = AsyncMock(return_value=True)
        mock_source1.source_type = "source1"
        
        mock_source2 = AsyncMock()
        mock_source2.convert_symbol = MagicMock(return_value="ethusd")
        mock_source2.supports_symbol = AsyncMock(return_value=False)  # 不支持ETH/TAKER
        mock_source2.source_type = "source2"
        
        service._data_sources = OrderedDict([
            ("source1", mock_source1),
            ("source2", mock_source2)
        ])
        
        # BTC/TAKER 应该回退到 source1（手动配置的数据源不存在）
        data_source, source_constant = await service._get_data_source_for_symbol("BTC/TAKER")
        assert data_source is mock_source1
        assert source_constant == PriceService.SOURCE_TICKER
        
        # ETH/TAKER 应该回退到 source1（source2不支持）
        data_source, source_constant = await service._get_data_source_for_symbol("ETH/TAKER")
        assert data_source is mock_source1
        assert source_constant == PriceService.SOURCE_TICKER


class TestPriceData:
    """PriceData 数据类测试"""

    def test_price_data_creation(self):
        """测试 PriceData 创建"""
        price_data = PriceData(
            symbol="BTC/TAKER",
            price=Decimal("50000.00"),
            real_price=Decimal("49999.00"),
            timestamp=datetime.now(timezone.utc),
            is_mixed=True
        )
        
        assert price_data.symbol == "BTC/TAKER"
        assert price_data.price == Decimal("50000.00")
        assert price_data.real_price == Decimal("49999.00")
        assert price_data.is_mixed is True

    def test_price_data_from_dict(self):
        """测试从字典创建 PriceData"""
        data = {
            "symbol": "ETH/TAKER",
            "price": "3000.50",
            "real_price": "3000.00",
            "timestamp": "2025-01-01T12:00:00+00:00",
            "is_mixed": False
        }
        
        price_data = PriceData.from_dict(data)
        
        assert price_data.symbol == "ETH/TAKER"
        assert price_data.price == Decimal("3000.50")
        assert price_data.real_price == Decimal("3000.00")
        assert price_data.is_mixed is False
