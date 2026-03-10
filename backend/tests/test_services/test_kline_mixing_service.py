"""
K 线混合服务测试模块

测试 K 线混合服务的核心功能

Requirements: 2.1-2.6, 3.1-3.10
"""
import pytest
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

from services.kline_mixing_service import KlineMixingService, TARGET_SOURCES


class TestKlineMixingServiceConstants:
    """测试常量定义"""
    
    def test_target_sources_defined(self):
        """测试 TARGET_SOURCES 常量已定义"""
        assert TARGET_SOURCES is not None
        assert 'PRICE_ENGINE_MIXED' in TARGET_SOURCES
        assert 'PRICE_ENGINE_BACKFILL' in TARGET_SOURCES
        assert 'PRICE_ENGINE_TAIL_FILL' in TARGET_SOURCES


class TestKlineMixingServiceHelpers:
    """测试辅助方法"""
    
    def setup_method(self):
        """每个测试方法前初始化服务实例"""
        self.service = KlineMixingService()
    
    def test_get_minute_key_from_timestamp(self):
        """测试从毫秒时间戳获取分钟键"""
        # 使用已知的 UTC 时间戳
        # 1704110400000 = 2024-01-01 12:00:00 UTC
        timestamp_ms = 1704110400000
        result = self.service._get_minute_key(timestamp_ms)
        assert result == "2024-01-01 12:00"
    
    def test_get_minute_key_from_datetime(self):
        """测试从 datetime 获取分钟键"""
        dt = datetime(2024, 1, 1, 12, 30, 45, tzinfo=timezone.utc)
        result = self.service._get_minute_key_from_datetime(dt)
        assert result == "2024-01-01 12:30"
    
    def test_get_minute_key_from_datetime_naive(self):
        """测试从无时区 datetime 获取分钟键"""
        dt = datetime(2024, 1, 1, 12, 30, 45)
        result = self.service._get_minute_key_from_datetime(dt)
        assert result == "2024-01-01 12:30"
    
    def test_group_by_minute_empty(self):
        """测试空列表分组"""
        result = self.service._group_by_minute([])
        assert result == {}
    
    def test_group_by_minute_single(self):
        """测试单条记录分组"""
        snapshots = [
            {"timestamp": datetime(2024, 1, 1, 12, 30, 0, tzinfo=timezone.utc), "price": "100"}
        ]
        result = self.service._group_by_minute(snapshots)
        assert "2024-01-01 12:30" in result
        assert len(result["2024-01-01 12:30"]) == 1
    
    def test_group_by_minute_multiple_same_minute(self):
        """测试同一分钟多条记录分组"""
        snapshots = [
            {"timestamp": datetime(2024, 1, 1, 12, 30, 0, tzinfo=timezone.utc), "price": "100"},
            {"timestamp": datetime(2024, 1, 1, 12, 30, 30, tzinfo=timezone.utc), "price": "101"},
            {"timestamp": datetime(2024, 1, 1, 12, 30, 59, tzinfo=timezone.utc), "price": "102"},
        ]
        result = self.service._group_by_minute(snapshots)
        assert len(result) == 1
        assert len(result["2024-01-01 12:30"]) == 3
    
    def test_group_by_minute_multiple_different_minutes(self):
        """测试不同分钟多条记录分组"""
        snapshots = [
            {"timestamp": datetime(2024, 1, 1, 12, 30, 0, tzinfo=timezone.utc), "price": "100"},
            {"timestamp": datetime(2024, 1, 1, 12, 31, 0, tzinfo=timezone.utc), "price": "101"},
            {"timestamp": datetime(2024, 1, 1, 12, 32, 0, tzinfo=timezone.utc), "price": "102"},
        ]
        result = self.service._group_by_minute(snapshots)
        assert len(result) == 3
        assert "2024-01-01 12:30" in result
        assert "2024-01-01 12:31" in result
        assert "2024-01-01 12:32" in result


class TestSynthesizeKline:
    """测试 K 线合成逻辑"""
    
    def setup_method(self):
        """每个测试方法前初始化服务实例"""
        self.service = KlineMixingService()
    
    def test_synthesize_kline_single_snapshot(self):
        """测试单条快照合成 K 线"""
        original_kline = {
            "open_time": 1704111000000,
            "open": "100.00",
            "high": "105.00",
            "low": "95.00",
            "close": "102.00",
            "volume": "1000.5",
            "close_time": 1704111059999,
            "quote_volume": "100500.00",
            "trades": 500,
            "taker_buy_volume": "600.3",
            "taker_buy_quote_volume": "60300.00"
        }
        snapshots = [
            {"price": Decimal("101.50"), "timestamp": datetime(2024, 1, 1, 12, 30, 30, tzinfo=timezone.utc)}
        ]
        
        result = self.service._synthesize_kline(original_kline, snapshots)
        
        # OHLC 应该都是同一个价格
        assert result["open"] == "101.50"
        assert result["high"] == "101.50"
        assert result["low"] == "101.50"
        assert result["close"] == "101.50"
        # Volume 应该使用币安原始数据
        assert result["volume"] == "1000.5"
        # 其他字段保持不变
        assert result["open_time"] == 1704111000000
        assert result["close_time"] == 1704111059999

    def test_synthesize_kline_multiple_snapshots(self):
        """测试多条快照合成 K 线 - OHLC 计算"""
        original_kline = {
            "open_time": 1704111000000,
            "open": "100.00",
            "high": "105.00",
            "low": "95.00",
            "close": "102.00",
            "volume": "1000.5",
            "close_time": 1704111059999,
            "quote_volume": "100500.00",
            "trades": 500,
            "taker_buy_volume": "600.3",
            "taker_buy_quote_volume": "60300.00"
        }
        # 按时间顺序排列的快照
        snapshots = [
            {"price": Decimal("100.00"), "timestamp": datetime(2024, 1, 1, 12, 30, 0, tzinfo=timezone.utc)},
            {"price": Decimal("105.50"), "timestamp": datetime(2024, 1, 1, 12, 30, 15, tzinfo=timezone.utc)},
            {"price": Decimal("98.00"), "timestamp": datetime(2024, 1, 1, 12, 30, 30, tzinfo=timezone.utc)},
            {"price": Decimal("102.25"), "timestamp": datetime(2024, 1, 1, 12, 30, 45, tzinfo=timezone.utc)},
        ]
        
        result = self.service._synthesize_kline(original_kline, snapshots)
        
        # Open: 第一条记录的 price (Requirement 3.5)
        assert result["open"] == "100.00"
        # Close: 最后一条记录的 price (Requirement 3.6)
        assert result["close"] == "102.25"
        # High: 所有记录 price 的最大值 (Requirement 3.7)
        assert result["high"] == "105.50"
        # Low: 所有记录 price 的最小值 (Requirement 3.8)
        assert result["low"] == "98.00"
        # Volume: 使用币安原始成交量 (Requirement 3.9)
        assert result["volume"] == "1000.5"
    
    def test_synthesize_kline_preserves_other_fields(self):
        """测试合成 K 线保留其他字段"""
        original_kline = {
            "open_time": 1704111000000,
            "open": "100.00",
            "high": "105.00",
            "low": "95.00",
            "close": "102.00",
            "volume": "1000.5",
            "close_time": 1704111059999,
            "quote_volume": "100500.00",
            "trades": 500,
            "taker_buy_volume": "600.3",
            "taker_buy_quote_volume": "60300.00"
        }
        snapshots = [
            {"price": Decimal("101.00"), "timestamp": datetime(2024, 1, 1, 12, 30, 0, tzinfo=timezone.utc)}
        ]
        
        result = self.service._synthesize_kline(original_kline, snapshots)
        
        # 验证所有非 OHLC 字段保持不变
        assert result["open_time"] == original_kline["open_time"]
        assert result["close_time"] == original_kline["close_time"]
        assert result["volume"] == original_kline["volume"]
        assert result["quote_volume"] == original_kline["quote_volume"]
        assert result["trades"] == original_kline["trades"]
        assert result["taker_buy_volume"] == original_kline["taker_buy_volume"]
        assert result["taker_buy_quote_volume"] == original_kline["taker_buy_quote_volume"]


class TestGetMixedKlines:
    """测试获取混合 K 线"""
    
    def setup_method(self):
        """每个测试方法前初始化服务实例"""
        self.service = KlineMixingService()
    
    @pytest.mark.asyncio
    async def test_get_mixed_klines_no_binance_data(self):
        """测试数据源无数据时返回空列表"""
        mock_session = AsyncMock()
        
        with patch('services.kline_mixing_service.PriceService') as MockPriceService:
            mock_price_service = AsyncMock()
            mock_price_service.get_klines = AsyncMock(return_value=[])
            MockPriceService.create_instance = AsyncMock(return_value=mock_price_service)
            
            result = await self.service.get_mixed_klines(
                session=mock_session,
                symbol="BTC/TAKER",
                limit=100
            )
            
            assert result == []
    
    @pytest.mark.asyncio
    async def test_get_mixed_klines_no_snapshots(self):
        """测试无价格记录时返回数据源原始 K 线"""
        mock_session = AsyncMock()
        
        # 模拟数据源 K 线数据
        source_klines = [
            {
                "open_time": 1704111000000,
                "open": "100.00",
                "high": "105.00",
                "low": "95.00",
                "close": "102.00",
                "volume": "1000.5",
                "close_time": 1704111059999,
                "quote_volume": "100500.00",
                "trades": 500,
                "taker_buy_volume": "600.3",
                "taker_buy_quote_volume": "60300.00"
            }
        ]
        
        # 模拟空的数据库查询结果
        mock_result = MagicMock()
        mock_result.fetchall.return_value = []
        mock_session.execute = AsyncMock(return_value=mock_result)
        
        with patch('services.kline_mixing_service.PriceService') as MockPriceService:
            mock_price_service = AsyncMock()
            mock_price_service.get_klines = AsyncMock(return_value=source_klines)
            MockPriceService.create_instance = AsyncMock(return_value=mock_price_service)
            
            result = await self.service.get_mixed_klines(
                session=mock_session,
                symbol="BTC/TAKER",
                limit=100
            )
            
            # 应该返回原始数据源 K 线
            assert len(result) == 1
            assert result[0]["open"] == "100.00"
            assert result[0]["close"] == "102.00"
    
    @pytest.mark.asyncio
    async def test_get_mixed_klines_with_snapshots(self):
        """测试有价格记录时正确合成 OHLC"""
        mock_session = AsyncMock()
        
        # 使用 2024-01-01 12:10:00 UTC 作为基准时间
        # 1704110400000 = 2024-01-01 12:00:00 UTC
        # 1704110460000 = 2024-01-01 12:01:00 UTC
        base_time_ms = 1704110400000  # 2024-01-01 12:00:00 UTC
        
        # 模拟数据源 K 线数据
        source_klines = [
            {
                "open_time": base_time_ms,
                "open": "100.00",
                "high": "105.00",
                "low": "95.00",
                "close": "102.00",
                "volume": "1000.5",
                "close_time": base_time_ms + 59999,
                "quote_volume": "100500.00",
                "trades": 500,
                "taker_buy_volume": "600.3",
                "taker_buy_quote_volume": "60300.00"
            }
        ]
        
        # 模拟数据库查询结果 - 时间戳在同一分钟内
        mock_row = MagicMock()
        mock_row.symbol = "BTC/TAKER"
        mock_row.price = Decimal("101.50")
        mock_row.real_price = Decimal("100.00")
        mock_row.source = "PRICE_ENGINE_MIXED"
        mock_row.timestamp = datetime(2024, 1, 1, 12, 0, 30, tzinfo=timezone.utc)  # 12:00:30 UTC
        
        mock_result = MagicMock()
        mock_result.fetchall.return_value = [mock_row]
        mock_session.execute = AsyncMock(return_value=mock_result)
        
        with patch('services.kline_mixing_service.PriceService') as MockPriceService:
            mock_price_service = AsyncMock()
            mock_price_service.get_klines = AsyncMock(return_value=source_klines)
            MockPriceService.create_instance = AsyncMock(return_value=mock_price_service)
            
            result = await self.service.get_mixed_klines(
                session=mock_session,
                symbol="BTC/TAKER",
                limit=100
            )
            
            # 应该使用快照价格合成 K 线
            assert len(result) == 1
            assert result[0]["open"] == "101.50"
            assert result[0]["close"] == "101.50"
            assert result[0]["high"] == "101.50"
            assert result[0]["low"] == "101.50"
            # Volume 应该保持数据源原始数据
            assert result[0]["volume"] == "1000.5"
    
    @pytest.mark.asyncio
    async def test_get_mixed_klines_partial_coverage(self):
        """测试部分分钟有记录、部分无记录的混合场景"""
        mock_session = AsyncMock()
        
        # 使用 2024-01-01 12:00:00 UTC 作为基准时间
        base_time_ms = 1704110400000  # 2024-01-01 12:00:00 UTC
        
        # 模拟两根数据源 K 线数据
        source_klines = [
            {
                "open_time": base_time_ms,  # 2024-01-01 12:00:00 UTC
                "open": "100.00",
                "high": "105.00",
                "low": "95.00",
                "close": "102.00",
                "volume": "1000.5",
                "close_time": base_time_ms + 59999,
                "quote_volume": "100500.00",
                "trades": 500,
                "taker_buy_volume": "600.3",
                "taker_buy_quote_volume": "60300.00"
            },
            {
                "open_time": base_time_ms + 60000,  # 2024-01-01 12:01:00 UTC
                "open": "102.00",
                "high": "108.00",
                "low": "101.00",
                "close": "107.00",
                "volume": "1200.5",
                "close_time": base_time_ms + 119999,
                "quote_volume": "120500.00",
                "trades": 600,
                "taker_buy_volume": "700.3",
                "taker_buy_quote_volume": "70300.00"
            }
        ]
        
        # 只有第一分钟有快照数据 (12:00:30 UTC)
        mock_row = MagicMock()
        mock_row.symbol = "BTC/TAKER"
        mock_row.price = Decimal("101.50")
        mock_row.real_price = Decimal("100.00")
        mock_row.source = "PRICE_ENGINE_MIXED"
        mock_row.timestamp = datetime(2024, 1, 1, 12, 0, 30, tzinfo=timezone.utc)
        
        mock_result = MagicMock()
        mock_result.fetchall.return_value = [mock_row]
        mock_session.execute = AsyncMock(return_value=mock_result)
        
        with patch('services.kline_mixing_service.PriceService') as MockPriceService:
            mock_price_service = AsyncMock()
            mock_price_service.get_klines = AsyncMock(return_value=source_klines)
            MockPriceService.create_instance = AsyncMock(return_value=mock_price_service)
            
            result = await self.service.get_mixed_klines(
                session=mock_session,
                symbol="BTC/TAKER",
                limit=100
            )
            
            assert len(result) == 2
            
            # 第一根 K 线应该使用快照合成
            assert result[0]["open"] == "101.50"
            assert result[0]["close"] == "101.50"
            
            # 第二根 K 线应该使用数据源原始数据
            assert result[1]["open"] == "102.00"
            assert result[1]["close"] == "107.00"


class TestQueryPriceSnapshots:
    """测试价格快照查询"""
    
    def setup_method(self):
        """每个测试方法前初始化服务实例"""
        self.service = KlineMixingService()
    
    @pytest.mark.asyncio
    async def test_query_price_snapshots_empty(self):
        """测试查询无结果"""
        mock_session = AsyncMock()
        mock_result = MagicMock()
        mock_result.fetchall.return_value = []
        mock_session.execute = AsyncMock(return_value=mock_result)
        
        result = await self.service._query_price_snapshots(
            session=mock_session,
            symbol="BTC/TAKER",
            start_time=1704111000000,
            end_time=1704111060000
        )
        
        assert result == []
    
    @pytest.mark.asyncio
    async def test_query_price_snapshots_with_data(self):
        """测试查询有结果"""
        mock_session = AsyncMock()
        
        mock_row = MagicMock()
        mock_row.symbol = "BTC/TAKER"
        mock_row.price = Decimal("101.50")
        mock_row.real_price = Decimal("100.00")
        mock_row.source = "PRICE_ENGINE_MIXED"
        mock_row.timestamp = datetime(2024, 1, 1, 12, 30, 30, tzinfo=timezone.utc)
        
        mock_result = MagicMock()
        mock_result.fetchall.return_value = [mock_row]
        mock_session.execute = AsyncMock(return_value=mock_result)
        
        result = await self.service._query_price_snapshots(
            session=mock_session,
            symbol="BTC/TAKER",
            start_time=1704111000000,
            end_time=1704111060000
        )
        
        assert len(result) == 1
        assert result[0]["symbol"] == "BTC/TAKER"
        assert result[0]["price"] == Decimal("101.50")
        assert result[0]["source"] == "PRICE_ENGINE_MIXED"
    
    @pytest.mark.asyncio
    async def test_query_price_snapshots_limit_warning(self):
        """测试查询结果超过 10000 条时记录警告"""
        mock_session = AsyncMock()
        
        # 创建 10000 条模拟数据
        mock_rows = []
        for i in range(10000):
            mock_row = MagicMock()
            mock_row.symbol = "BTC/TAKER"
            mock_row.price = Decimal("100.00")
            mock_row.real_price = Decimal("100.00")
            mock_row.source = "PRICE_ENGINE_MIXED"
            mock_row.timestamp = datetime(2024, 1, 1, 12, 30, 0, tzinfo=timezone.utc)
            mock_rows.append(mock_row)
        
        mock_result = MagicMock()
        mock_result.fetchall.return_value = mock_rows
        mock_session.execute = AsyncMock(return_value=mock_result)
        
        with patch('services.kline_mixing_service.logger') as mock_logger:
            result = await self.service._query_price_snapshots(
                session=mock_session,
                symbol="BTC/TAKER",
                start_time=1704111000000,
                end_time=1704111060000
            )
            
            # 应该记录警告日志
            mock_logger.warning.assert_called_once()
            assert "hit limit" in mock_logger.warning.call_args[0][0]
