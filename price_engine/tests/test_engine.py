"""
Price Engine Integration Tests

测试价格引擎主服务的基本功能：
- 组件初始化
- 启动和关闭流程
- 价格更新处理

需求：1.1-1.5
"""

import asyncio
from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from engine import PriceEngine
from binance_ws import TickerData


# ============================================================================
# Test Fixtures
# ============================================================================

@pytest.fixture
def engine():
    """创建价格引擎实例。"""
    return PriceEngine()


@pytest.fixture
def sample_ticker_data():
    """创建示例 ticker 数据。"""
    return TickerData(
        symbol="BTCUSDT",
        platform_symbol="BTC/TAKER",
        price=Decimal("94500.00"),
        timestamp=datetime.now(timezone.utc)
    )


# ============================================================================
# Unit Tests
# ============================================================================

class TestPriceEngineInitialization:
    """价格引擎初始化测试。"""
    
    def test_engine_creation(self, engine):
        """测试价格引擎创建。"""
        assert engine is not None
        assert not engine.is_running
        assert engine._data_source_manager is None
        assert engine._priority_queue is None
        assert engine._calculator is None


class TestIsMixedStateDetection:
    """
    is_mixed 状态检测测试。
    
    新实现：通过 calculator 的缓存判断 last_is_mixed 状态
    - last_record is None → last_is_mixed = False
    - last_record.last_price == last_record.last_mixed_price → last_is_mixed = False
    - 否则 → last_is_mixed = True
    
    需求：1.1, 1.2, 1.3, 9.1, 9.2, 9.3
    """
    
    @pytest.fixture
    def engine_with_mocks(self):
        """创建带有 mock 组件的价格引擎。"""
        engine = PriceEngine()
        
        # Mock 核心组件
        engine._priority_queue = MagicMock()
        engine._calculator = MagicMock()
        engine._storage = MagicMock()
        
        # 设置默认返回值
        engine._storage.get_symbol_precision = MagicMock(return_value=None)
        engine._priority_queue.get_next_target = MagicMock(return_value=(None, None))
        engine._calculator._get_last_record = MagicMock(return_value=None)
        engine._calculator._update_cache = MagicMock()
        engine._calculator.calculate_mixed_price = MagicMock(return_value=Decimal("95000.00"))
        engine._storage.store_and_publish = AsyncMock()
        engine._storage._redis_client = AsyncMock()
        
        return engine
    
    @pytest.mark.asyncio
    async def test_first_price_no_previous_state(self, engine_with_mocks):
        """测试首次价格记录（无上一次状态）的处理 - last_record 为 None。"""
        engine = engine_with_mocks
        
        # last_record = None → last_is_mixed = False
        engine._calculator._get_last_record = MagicMock(return_value=None)
        # 设置返回值使 current_is_mixed = False（价格相同）

        # Mock 回调
        engine._on_mixed_phase_start = AsyncMock()
        engine._on_mixed_phase_end = AsyncMock()
        
        ticker_data = TickerData(
            symbol="BTCUSDT",
            platform_symbol="BTC/TAKER",
            price=Decimal("95000.00"),
            timestamp=datetime.now(timezone.utc)
        )
        
        await engine._on_price_update(ticker_data)
        
        # last_is_mixed=False, current_is_mixed=False → 无回调
        engine._on_mixed_phase_start.assert_not_called()
        engine._on_mixed_phase_end.assert_not_called()
    
    @pytest.mark.asyncio
    async def test_is_mixed_false_to_true_detection(self, engine_with_mocks):
        """测试 is_mixed 状态从 False → True 的检测。"""
        engine = engine_with_mocks
        
        # 模拟 last_is_mixed = False（last_price == last_mixed_price）
        mock_last_record = MagicMock()
        mock_last_record.last_price = Decimal("95000.00")
        mock_last_record.last_mixed_price = Decimal("95000.00")  # 相同 → last_is_mixed = False
        mock_last_record.last_ts = datetime.now(timezone.utc)
        engine._calculator._get_last_record = MagicMock(return_value=mock_last_record)
        
        # 设置 next_target 不为 None，使 current_is_mixed = True
        mock_target = MagicMock()
        mock_target.target_price = Decimal("96000.00")
        mock_target.target_time = datetime.now(timezone.utc)
        engine._priority_queue.get_next_target = MagicMock(return_value=(mock_target, None))
        
        # Mock _on_mixed_phase_start
        engine._on_mixed_phase_start = AsyncMock()
        
        ticker_data = TickerData(
            symbol="BTCUSDT",
            platform_symbol="BTC/TAKER",
            price=Decimal("95000.00"),
            timestamp=datetime.now(timezone.utc)
        )
        
        await engine._on_price_update(ticker_data)
        
        # 验证 _on_mixed_phase_start 被调用
        engine._on_mixed_phase_start.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_is_mixed_true_to_false_detection(self, engine_with_mocks):
        """测试 is_mixed 状态从 True → False 的检测。"""
        engine = engine_with_mocks
        
        # 模拟 last_is_mixed = True（last_price != last_mixed_price）
        mock_last_record = MagicMock()
        mock_last_record.last_price = Decimal("95000.00")
        mock_last_record.last_mixed_price = Decimal("95500.00")  # 不同 → last_is_mixed = True
        mock_last_record.last_ts = datetime.now(timezone.utc)
        engine._calculator._get_last_record = MagicMock(return_value=mock_last_record)
        
        # Mock _on_mixed_phase_end
        engine._on_mixed_phase_end = AsyncMock()
        
        ticker_data = TickerData(
            symbol="BTCUSDT",
            platform_symbol="BTC/TAKER",
            price=Decimal("95000.00"),
            timestamp=datetime.now(timezone.utc)
        )
        
        await engine._on_price_update(ticker_data)
        
        # 验证 _on_mixed_phase_end 被调用
        engine._on_mixed_phase_end.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_is_mixed_stays_true_no_trigger(self, engine_with_mocks):
        """测试 is_mixed 保持 True 时不触发回调。"""
        engine = engine_with_mocks
        
        # 模拟 last_is_mixed = True（last_price != last_mixed_price）
        mock_last_record = MagicMock()
        mock_last_record.last_price = Decimal("95000.00")
        mock_last_record.last_mixed_price = Decimal("95500.00")  # 不同 → last_is_mixed = True
        mock_last_record.last_ts = datetime.now(timezone.utc)
        engine._calculator._get_last_record = MagicMock(return_value=mock_last_record)
        
        # 设置 next_target 不为 None，使 current_is_mixed = True
        mock_target = MagicMock()
        mock_target.target_price = Decimal("96000.00")
        mock_target.target_time = datetime.now(timezone.utc)
        engine._priority_queue.get_next_target = MagicMock(return_value=(mock_target, None))
        
        # Mock 回调
        engine._on_mixed_phase_start = AsyncMock()
        engine._on_mixed_phase_end = AsyncMock()
        
        ticker_data = TickerData(
            symbol="BTCUSDT",
            platform_symbol="BTC/TAKER",
            price=Decimal("95000.00"),
            timestamp=datetime.now(timezone.utc)
        )
        
        await engine._on_price_update(ticker_data)
        
        # 验证回调未被调用（因为 is_mixed 保持 True）
        engine._on_mixed_phase_start.assert_not_called()
        engine._on_mixed_phase_end.assert_not_called()
    
    @pytest.mark.asyncio
    async def test_is_mixed_stays_false_no_trigger(self, engine_with_mocks):
        """测试 is_mixed 保持 False 时不触发回调。"""
        engine = engine_with_mocks
        
        # 模拟 last_is_mixed = False（last_price == last_mixed_price）
        mock_last_record = MagicMock()
        mock_last_record.last_price = Decimal("95000.00")
        mock_last_record.last_mixed_price = Decimal("95000.00")  # 相同 → last_is_mixed = False
        mock_last_record.last_ts = datetime.now(timezone.utc)
        engine._calculator._get_last_record = MagicMock(return_value=mock_last_record)
        
        # Mock 回调
        engine._on_mixed_phase_start = AsyncMock()
        engine._on_mixed_phase_end = AsyncMock()
        
        ticker_data = TickerData(
            symbol="BTCUSDT",
            platform_symbol="BTC/TAKER",
            price=Decimal("95000.00"),
            timestamp=datetime.now(timezone.utc)
        )
        
        await engine._on_price_update(ticker_data)
        
        # 验证回调未被调用
        engine._on_mixed_phase_start.assert_not_called()
        engine._on_mixed_phase_end.assert_not_called()


class TestMixedPhaseCallbacks:
    """
    混合价格阶段回调测试。
    
    需求：1.4, 1.5, 9.4, 9.5, 9.6, 9.7
    """
    
    @pytest.fixture
    def engine_with_storage(self):
        """创建带有 mock storage 的价格引擎。"""
        engine = PriceEngine()
        
        # Mock storage
        engine._storage = MagicMock()
        engine._storage._redis_client = AsyncMock()
        engine._storage.backfill_minute_start = AsyncMock(return_value=5)
        
        return engine
    
    @pytest.mark.asyncio
    async def test_on_mixed_phase_start_increments_subscription(self, engine_with_storage):
        """测试混合阶段开始时增加订阅计数。"""
        engine = engine_with_storage
        
        # Mock Redis incr
        engine._storage._redis_client.incr = AsyncMock(return_value=2)
        engine._storage._redis_client.publish = AsyncMock()
        
        await engine._on_mixed_phase_start("BTC/TAKER", datetime.now(timezone.utc))
        
        # 验证 incr 被调用
        engine._storage._redis_client.incr.assert_called_once_with("subscription_count:BTC/TAKER")
    
    @pytest.mark.asyncio
    async def test_on_mixed_phase_start_publishes_when_count_is_one(self, engine_with_storage):
        """测试 count == 1 时发布订阅请求。"""
        engine = engine_with_storage
        
        # Mock Redis - count = 1
        engine._storage._redis_client.incr = AsyncMock(return_value=1)
        engine._storage._redis_client.publish = AsyncMock()
        
        await engine._on_mixed_phase_start("BTC/TAKER", datetime.now(timezone.utc))
        
        # 验证 publish 被调用
        engine._storage._redis_client.publish.assert_called_once()
        call_args = engine._storage._redis_client.publish.call_args
        assert "subscription_request:BTC/TAKER" in call_args[0][0]
    
    @pytest.mark.asyncio
    async def test_on_mixed_phase_start_no_publish_when_count_greater_than_one(self, engine_with_storage):
        """测试 count > 1 时不发布订阅请求。"""
        engine = engine_with_storage
        
        # Mock Redis - count = 2
        engine._storage._redis_client.incr = AsyncMock(return_value=2)
        engine._storage._redis_client.publish = AsyncMock()
        
        await engine._on_mixed_phase_start("BTC/TAKER", datetime.now(timezone.utc))
        
        # 验证 publish 未被调用
        engine._storage._redis_client.publish.assert_not_called()
    
    @pytest.mark.asyncio
    async def test_on_mixed_phase_end_decrements_subscription(self, engine_with_storage):
        """测试混合阶段结束时减少订阅计数。"""
        engine = engine_with_storage
        
        # Mock Redis decr
        engine._storage._redis_client.decr = AsyncMock(return_value=1)
        engine._storage._redis_client.publish = AsyncMock()
        
        await engine._on_mixed_phase_end("BTC/TAKER")
        
        # 验证 decr 被调用
        engine._storage._redis_client.decr.assert_called_once_with("subscription_count:BTC/TAKER")
    
    @pytest.mark.asyncio
    async def test_on_mixed_phase_end_publishes_when_count_is_zero(self, engine_with_storage):
        """测试 count == 0 时发布取消订阅请求。"""
        engine = engine_with_storage
        
        # Mock Redis - count = 0
        engine._storage._redis_client.decr = AsyncMock(return_value=0)
        engine._storage._redis_client.publish = AsyncMock()
        
        await engine._on_mixed_phase_end("BTC/TAKER")
        
        # 验证 publish 被调用
        engine._storage._redis_client.publish.assert_called_once()
        call_args = engine._storage._redis_client.publish.call_args
        assert "subscription_cancel:BTC/TAKER" in call_args[0][0]
    
    @pytest.mark.asyncio
    async def test_on_mixed_phase_end_no_publish_when_count_greater_than_zero(self, engine_with_storage):
        """测试 count > 0 时不发布取消订阅请求。"""
        engine = engine_with_storage
        
        # Mock Redis - count = 1
        engine._storage._redis_client.decr = AsyncMock(return_value=1)
        engine._storage._redis_client.publish = AsyncMock()
        
        await engine._on_mixed_phase_end("BTC/TAKER")
        
        # 验证 publish 未被调用
        engine._storage._redis_client.publish.assert_not_called()
    
    @pytest.mark.asyncio
    async def test_on_mixed_phase_end_prevents_negative_count(self, engine_with_storage):
        """测试防止计数变为负数。"""
        engine = engine_with_storage
        
        # Mock Redis - count = -1
        engine._storage._redis_client.decr = AsyncMock(return_value=-1)
        engine._storage._redis_client.set = AsyncMock()
        engine._storage._redis_client.publish = AsyncMock()
        
        await engine._on_mixed_phase_end("BTC/TAKER")
        
        # 验证 set 被调用以重置为 0
        engine._storage._redis_client.set.assert_called_once_with("subscription_count:BTC/TAKER", 0)
        
        # 验证 publish 被调用（因为最终 count = 0）
        engine._storage._redis_client.publish.assert_called_once()
