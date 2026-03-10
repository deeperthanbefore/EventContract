"""
Subscription Count Sync Tests

测试订阅计数同步功能：
- 定期轮询 subscription_count:* 键
- 根据计数主动订阅或取消订阅市场
- 增强健壮性，防止 Pub/Sub 消息丢失
"""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from engine import PriceEngine


# ============================================================================
# Test Fixtures
# ============================================================================

@pytest.fixture
def engine_with_sync_mocks():
    """创建带有 mock 组件的价格引擎（用于同步测试）。"""
    engine = PriceEngine()
    
    # Mock 核心组件
    engine._storage = MagicMock()
    engine._storage._redis_client = AsyncMock()
    
    engine._subscription_manager = MagicMock()
    engine._subscription_manager.is_subscribed = MagicMock(return_value=False)
    engine._subscription_manager.handle_subscribe_request = AsyncMock(return_value=True)
    engine._subscription_manager.handle_unsubscribe_request = AsyncMock(return_value=True)
    
    # 设置运行状态
    engine._running = True
    
    return engine


# ============================================================================
# Unit Tests for _sync_subscription_counts
# ============================================================================

class TestSyncSubscriptionCounts:
    """订阅计数同步功能测试。"""
    
    @pytest.mark.asyncio
    async def test_sync_no_subscription_keys(self, engine_with_sync_mocks):
        """测试没有 subscription_count 键时的情况。"""
        engine = engine_with_sync_mocks
        
        # Mock Redis scan 返回空
        engine._storage._redis_client.scan = AsyncMock(return_value=(0, []))
        
        await engine._sync_subscription_counts()
        
        # 验证 scan 被调用
        engine._storage._redis_client.scan.assert_called_once()
        # 验证没有调用订阅/取消订阅
        engine._subscription_manager.handle_subscribe_request.assert_not_called()
        engine._subscription_manager.handle_unsubscribe_request.assert_not_called()
    
    @pytest.mark.asyncio
    async def test_sync_subscribe_when_count_positive(self, engine_with_sync_mocks):
        """测试计数大于0时订阅市场。"""
        engine = engine_with_sync_mocks
        
        # Mock Redis 返回一个计数为1的键
        engine._storage._redis_client.scan = AsyncMock(return_value=(0, ["subscription_count:BTC/TAKER"]))
        engine._storage._redis_client.pipeline = MagicMock(return_value=AsyncMock())
        
        # Mock pipeline 执行
        mock_pipeline = AsyncMock()
        mock_pipeline.execute = AsyncMock(return_value=["1"])
        engine._storage._redis_client.pipeline = MagicMock(return_value=mock_pipeline)
        
        # 当前未订阅
        engine._subscription_manager.is_subscribed = MagicMock(return_value=False)
        
        await engine._sync_subscription_counts()
        
        # 验证订阅被调用
        engine._subscription_manager.handle_subscribe_request.assert_called_once_with("BTC/TAKER")
        engine._subscription_manager.handle_unsubscribe_request.assert_not_called()
    
    @pytest.mark.asyncio
    async def test_sync_no_action_when_already_subscribed(self, engine_with_sync_mocks):
        """测试已订阅时不重复订阅。"""
        engine = engine_with_sync_mocks
        
        # Mock Redis 返回一个计数为1的键
        engine._storage._redis_client.scan = AsyncMock(return_value=(0, ["subscription_count:BTC/TAKER"]))
        
        # Mock pipeline 执行
        mock_pipeline = AsyncMock()
        mock_pipeline.execute = AsyncMock(return_value=["1"])
        engine._storage._redis_client.pipeline = MagicMock(return_value=mock_pipeline)
        
        # 已经订阅
        engine._subscription_manager.is_subscribed = MagicMock(return_value=True)
        
        await engine._sync_subscription_counts()
        
        # 验证订阅未被调用（因为已经订阅）
        engine._subscription_manager.handle_subscribe_request.assert_not_called()
        engine._subscription_manager.handle_unsubscribe_request.assert_not_called()
    
    @pytest.mark.asyncio
    async def test_sync_unsubscribe_when_count_zero(self, engine_with_sync_mocks):
        """测试计数为0时取消订阅市场。"""
        engine = engine_with_sync_mocks
        
        # Mock Redis 返回一个计数为0的键
        engine._storage._redis_client.scan = AsyncMock(return_value=(0, ["subscription_count:BTC/TAKER"]))
        
        # Mock pipeline 执行
        mock_pipeline = AsyncMock()
        mock_pipeline.execute = AsyncMock(return_value=["0"])
        engine._storage._redis_client.pipeline = MagicMock(return_value=mock_pipeline)
        
        # 当前已订阅，没有倒计时在运行
        engine._subscription_manager.is_subscribed = MagicMock(return_value=True)
        engine._subscription_manager.is_countdown_active = MagicMock(return_value=False)
        
        await engine._sync_subscription_counts()
        
        # 验证取消订阅被调用
        engine._subscription_manager.handle_unsubscribe_request.assert_called_once_with("BTC/TAKER")
        engine._subscription_manager.handle_subscribe_request.assert_not_called()
    
    @pytest.mark.asyncio
    async def test_sync_unsubscribe_when_count_negative(self, engine_with_sync_mocks):
        """测试计数为负数时取消订阅市场。"""
        engine = engine_with_sync_mocks
        
        # Mock Redis 返回一个计数为-1的键
        engine._storage._redis_client.scan = AsyncMock(return_value=(0, ["subscription_count:BTC/TAKER"]))
        
        # Mock pipeline 执行
        mock_pipeline = AsyncMock()
        mock_pipeline.execute = AsyncMock(return_value=["-1"])
        engine._storage._redis_client.pipeline = MagicMock(return_value=mock_pipeline)
        
        # 当前已订阅，没有倒计时在运行
        engine._subscription_manager.is_subscribed = MagicMock(return_value=True)
        engine._subscription_manager.is_countdown_active = MagicMock(return_value=False)
        
        await engine._sync_subscription_counts()
        
        # 验证取消订阅被调用
        engine._subscription_manager.handle_unsubscribe_request.assert_called_once_with("BTC/TAKER")
    
    @pytest.mark.asyncio
    async def test_sync_no_action_when_already_unsubscribed(self, engine_with_sync_mocks):
        """测试已取消订阅时不重复取消。"""
        engine = engine_with_sync_mocks
        
        # Mock Redis 返回一个计数为0的键
        engine._storage._redis_client.scan = AsyncMock(return_value=(0, ["subscription_count:BTC/TAKER"]))
        
        # Mock pipeline 执行
        mock_pipeline = AsyncMock()
        mock_pipeline.execute = AsyncMock(return_value=["0"])
        engine._storage._redis_client.pipeline = MagicMock(return_value=mock_pipeline)
        
        # 当前未订阅
        engine._subscription_manager.is_subscribed = MagicMock(return_value=False)
        
        await engine._sync_subscription_counts()
        
        # 验证取消订阅未被调用（因为已经未订阅）
        engine._subscription_manager.handle_subscribe_request.assert_not_called()
        engine._subscription_manager.handle_unsubscribe_request.assert_not_called()
    
    @pytest.mark.asyncio
    async def test_sync_multiple_symbols(self, engine_with_sync_mocks):
        """测试多个交易对的同步。"""
        engine = engine_with_sync_mocks
        
        # Mock Redis 返回多个键
        engine._storage._redis_client.scan = AsyncMock(return_value=(0, [
            "subscription_count:BTC/TAKER",
            "subscription_count:ETH/TAKER",
            "subscription_count:XRP/TAKER"
        ]))
        
        # Mock pipeline 执行 - BTC: 1, ETH: 0, XRP: 2
        mock_pipeline = AsyncMock()
        mock_pipeline.execute = AsyncMock(return_value=["1", "0", "2"])
        engine._storage._redis_client.pipeline = MagicMock(return_value=mock_pipeline)
        
        # 当前状态：BTC未订阅，ETH已订阅且无倒计时，XRP未订阅
        engine._subscription_manager.is_subscribed = MagicMock(side_effect=[
            False,  # BTC/TAKER
            True,   # ETH/TAKER
            False   # XRP/TAKER
        ])
        engine._subscription_manager.is_countdown_active = MagicMock(side_effect=[
            False,  # BTC/TAKER
            False,  # ETH/TAKER
            False   # XRP/TAKER
        ])
        
        await engine._sync_subscription_counts()
        
        # 验证订阅被调用两次（BTC和XRP）
        assert engine._subscription_manager.handle_subscribe_request.call_count == 2
        engine._subscription_manager.handle_subscribe_request.assert_any_call("BTC/TAKER")
        engine._subscription_manager.handle_subscribe_request.assert_any_call("XRP/TAKER")
        
        # 验证取消订阅被调用一次（ETH）
        engine._subscription_manager.handle_unsubscribe_request.assert_called_once_with("ETH/TAKER")
    
    @pytest.mark.asyncio
    async def test_sync_empty_value_treated_as_zero(self, engine_with_sync_mocks):
        """测试空值被视为0。"""
        engine = engine_with_sync_mocks
        
        # Mock Redis 返回一个空值的键
        engine._storage._redis_client.scan = AsyncMock(return_value=(0, ["subscription_count:BTC/TAKER"]))
        
        # Mock pipeline 执行 - 返回 None（空值）
        mock_pipeline = AsyncMock()
        mock_pipeline.execute = AsyncMock(return_value=[None])
        engine._storage._redis_client.pipeline = MagicMock(return_value=mock_pipeline)
        
        # 当前已订阅，没有倒计时在运行
        engine._subscription_manager.is_subscribed = MagicMock(return_value=True)
        engine._subscription_manager.is_countdown_active = MagicMock(return_value=False)
        
        await engine._sync_subscription_counts()
        
        # 验证取消订阅被调用（因为空值被视为0）
        engine._subscription_manager.handle_unsubscribe_request.assert_called_once_with("BTC/TAKER")
    
    @pytest.mark.asyncio
    async def test_sync_invalid_value_treated_as_zero(self, engine_with_sync_mocks):
        """测试无效值被视为0。"""
        engine = engine_with_sync_mocks
        
        # Mock Redis 返回一个无效值的键
        engine._storage._redis_client.scan = AsyncMock(return_value=(0, ["subscription_count:BTC/TAKER"]))
        
        # Mock pipeline 执行 - 返回无效值
        mock_pipeline = AsyncMock()
        mock_pipeline.execute = AsyncMock(return_value=["invalid"])
        engine._storage._redis_client.pipeline = MagicMock(return_value=mock_pipeline)
        
        # 当前已订阅，没有倒计时在运行
        engine._subscription_manager.is_subscribed = MagicMock(return_value=True)
        engine._subscription_manager.is_countdown_active = MagicMock(return_value=False)
        
        await engine._sync_subscription_counts()
        
        # 验证取消订阅被调用（因为无效值被视为0）
        engine._subscription_manager.handle_unsubscribe_request.assert_called_once_with("BTC/TAKER")
    
    @pytest.mark.asyncio
    async def test_sync_skips_when_countdown_active(self, engine_with_sync_mocks):
        """测试当倒计时已激活时，同步任务跳过取消订阅。"""
        engine = engine_with_sync_mocks
        
        # Mock Redis 返回一个计数为0的键
        engine._storage._redis_client.scan = AsyncMock(return_value=(0, ["subscription_count:BTC/TAKER"]))
        
        # Mock pipeline 执行
        mock_pipeline = AsyncMock()
        mock_pipeline.execute = AsyncMock(return_value=["0"])
        engine._storage._redis_client.pipeline = MagicMock(return_value=mock_pipeline)
        
        # 当前已订阅，且倒计时已激活
        engine._subscription_manager.is_subscribed = MagicMock(return_value=True)
        engine._subscription_manager.is_countdown_active = MagicMock(return_value=True)
        
        await engine._sync_subscription_counts()
        
        # 验证取消订阅未被调用（因为倒计时已激活）
        engine._subscription_manager.handle_unsubscribe_request.assert_not_called()
    
    @pytest.mark.asyncio
    async def test_sync_no_redis_client(self, engine_with_sync_mocks):
        """测试没有 Redis 客户端时的处理。"""
        engine = engine_with_sync_mocks
        
        # 设置 Redis 客户端为 None
        engine._storage._redis_client = None
        
        await engine._sync_subscription_counts()
        
        # 验证没有调用订阅/取消订阅
        engine._subscription_manager.handle_subscribe_request.assert_not_called()
        engine._subscription_manager.handle_unsubscribe_request.assert_not_called()


# ============================================================================
# Test for _run_subscription_sync_loop
# ============================================================================

class TestSubscriptionSyncLoop:
    """订阅计数同步循环测试。"""
    
    @pytest.mark.asyncio
    async def test_sync_loop_runs_periodically(self):
        """测试同步循环定期执行。"""
        engine = PriceEngine()
        engine._running = True
        engine._subscription_sync_interval = 0.1  # 100ms 用于测试
        
        # Mock _sync_subscription_counts
        call_count = 0
        async def mock_sync():
            nonlocal call_count
            call_count += 1
            if call_count >= 2:
                engine._running = False  # 停止循环
        
        engine._sync_subscription_counts = mock_sync
        
        await engine._run_subscription_sync_loop()
        
        # 验证同步被调用至少2次
        assert call_count >= 2
    
    @pytest.mark.asyncio
    async def test_sync_loop_handles_exception(self):
        """测试同步循环处理异常。"""
        engine = PriceEngine()
        engine._running = True
        engine._subscription_sync_interval = 0.1
        
        call_count = 0
        async def mock_sync_with_error():
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise Exception("Test error")
            else:
                engine._running = False
        
        engine._sync_subscription_counts = mock_sync_with_error
        
        # 不应该抛出异常
        await engine._run_subscription_sync_loop()
        
        # 验证同步被调用至少2次（即使第一次出错）
        assert call_count >= 2
    
    @pytest.mark.asyncio
    async def test_sync_loop_stops_when_not_running(self):
        """测试当 _running 为 False 时循环停止。"""
        engine = PriceEngine()
        engine._running = False
        engine._subscription_sync_interval = 0.1
        
        call_count = 0
        async def mock_sync():
            nonlocal call_count
            call_count += 1
        
        engine._sync_subscription_counts = mock_sync
        
        await engine._run_subscription_sync_loop()
        
        # 验证同步没有被调用
        assert call_count == 0
    
    @pytest.mark.asyncio
    async def test_sync_loop_handles_cancellation(self):
        """测试同步循环处理取消。"""
        engine = PriceEngine()
        engine._running = True
        engine._subscription_sync_interval = 0.1
        
        async def mock_sync():
            pass
        
        engine._sync_subscription_counts = mock_sync
        
        # 创建任务并立即取消
        task = asyncio.create_task(engine._run_subscription_sync_loop())
        await asyncio.sleep(0.05)
        task.cancel()
        
        try:
            await task
        except asyncio.CancelledError:
            pass  # 预期行为


# ============================================================================
# Integration Tests
# ============================================================================

class TestSubscriptionSyncIntegration:
    """订阅计数同步集成测试。"""
    
    @pytest.mark.asyncio
    async def test_sync_loop_started_with_engine(self):
        """测试同步循环随引擎启动。"""
        engine = PriceEngine()
        
        # Mock 依赖
        with patch.object(engine, '_connect_database', new=AsyncMock(return_value=True)):
            with patch.object(engine, '_initialize_components', new=AsyncMock(return_value=True)):
                with patch.object(engine, '_load_price_targets', new=AsyncMock(return_value=True)):
                    with patch.object(engine, '_data_source_manager') as mock_dsm:
                        with patch.object(engine, '_redis_listener') as mock_listener:
                            with patch.object(engine, '_priority_queue') as mock_pq:
                                with patch.object(engine, '_price_history_cleanup') as mock_cleanup:
                                    mock_dsm.connect_all = AsyncMock()
                                    mock_listener.start = AsyncMock()
                                    mock_pq.start_cleanup_task = AsyncMock()
                                    mock_cleanup.start_cleanup_task = AsyncMock()
                                    
                                    # 启动引擎
                                    await engine.start()
                                    
                                    # 验证同步任务被创建
                                    assert engine._subscription_sync_task is not None
                                    
                                    # 清理
                                    engine._running = False
                                    if engine._subscription_sync_task:
                                        engine._subscription_sync_task.cancel()
                                        try:
                                            await engine._subscription_sync_task
                                        except asyncio.CancelledError:
                                            pass
    
    def test_stats_includes_subscription_sync(self):
        """测试统计信息包含同步任务状态。"""
        engine = PriceEngine()
        engine._running = False
        
        # Mock 其他组件
        engine._data_source_manager = None
        engine._priority_queue = None
        engine._calculator = None
        engine._storage = None
        engine._subscription_manager = None
        engine._redis_listener = None
        engine._price_history_cleanup = None
        engine._subscription_sync_task = None
        
        stats = engine.get_stats()
        
        # 验证统计信息包含 subscription_sync
        assert "subscription_sync" in stats.get("components", {})
        sync_stats = stats["components"]["subscription_sync"]
        assert "running" in sync_stats
        assert "interval_seconds" in sync_stats
        assert sync_stats["interval_seconds"] == 10
