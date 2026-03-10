"""
Subscription Manager Tests

测试订阅管理器的核心功能：
- 处理订阅请求
- 处理取消订阅请求
- 倒计时管理
- 优先队列检查

需求：24.1-24.10
"""

import asyncio
import pytest
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

from subscription_manager import SubscriptionManager, SubscriptionState


class TestSubscriptionState:
    """测试 SubscriptionState 数据类"""
    
    def test_default_state(self):
        """测试默认状态"""
        state = SubscriptionState()
        
        assert state.subscribed is False
        assert state.countdown_task is None
        assert state.subscribed_at is None
        assert state.countdown_started_at is None
    
    def test_subscribed_state(self):
        """测试已订阅状态"""
        now = datetime.now(timezone.utc)
        state = SubscriptionState(
            subscribed=True,
            subscribed_at=now
        )
        
        assert state.subscribed is True
        assert state.subscribed_at == now


class TestSubscriptionManager:
    """测试 SubscriptionManager 类"""
    
    @pytest.fixture
    def manager(self):
        """创建订阅管理器实例"""
        return SubscriptionManager(countdown_seconds=1)  # 使用 1 秒倒计时加速测试
    
    @pytest.fixture
    def mock_subscribe_callback(self):
        """创建模拟订阅回调"""
        return AsyncMock(return_value=True)
    
    @pytest.fixture
    def mock_unsubscribe_callback(self):
        """创建模拟取消订阅回调"""
        return AsyncMock(return_value=True)
    
    @pytest.fixture
    def mock_has_future_targets_callback(self):
        """创建模拟检查未来目标回调"""
        return MagicMock(return_value=False)
    
    @pytest.mark.asyncio
    async def test_handle_subscribe_request_new_symbol(
        self, 
        manager, 
        mock_subscribe_callback
    ):
        """
        测试订阅新交易对
        
        需求：24.3 - 检查该交易对是否已订阅，如未订阅则动态添加订阅
        """
        manager.set_subscribe_callback(mock_subscribe_callback)
        
        result = await manager.handle_subscribe_request("BTC/TAKER")
        
        assert result is True
        assert manager.is_subscribed("BTC/TAKER") is True
        mock_subscribe_callback.assert_called_once_with("BTC/TAKER")
    
    @pytest.mark.asyncio
    async def test_handle_subscribe_request_already_subscribed(
        self, 
        manager, 
        mock_subscribe_callback
    ):
        """
        测试重复订阅同一交易对
        
        需求：24.2 - 同一交易对被多个前端客户端请求时仅维护一个币安订阅
        """
        manager.set_subscribe_callback(mock_subscribe_callback)
        
        # 第一次订阅
        await manager.handle_subscribe_request("BTC/TAKER")
        
        # 第二次订阅
        result = await manager.handle_subscribe_request("BTC/TAKER")
        
        assert result is True
        # 回调只应该被调用一次
        mock_subscribe_callback.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_handle_subscribe_request_cancels_countdown(
        self, 
        manager, 
        mock_subscribe_callback,
        mock_unsubscribe_callback,
        mock_has_future_targets_callback
    ):
        """
        测试订阅请求取消倒计时
        
        需求：24.7 - 60 秒倒计时期间接收到新订阅请求时取消倒计时并保持订阅
        """
        manager.set_subscribe_callback(mock_subscribe_callback)
        manager.set_unsubscribe_callback(mock_unsubscribe_callback)
        manager.set_has_future_targets_callback(mock_has_future_targets_callback)
        
        # 订阅
        await manager.handle_subscribe_request("BTC/TAKER")
        
        # 触发取消订阅（启动倒计时）
        await manager.handle_unsubscribe_request("BTC/TAKER")
        
        # 确认倒计时已启动
        assert manager.is_countdown_active("BTC/TAKER") is True
        
        # 重新订阅（应该取消倒计时）
        await manager.handle_subscribe_request("BTC/TAKER")
        
        # 倒计时应该被取消
        assert manager.is_countdown_active("BTC/TAKER") is False
        
        # 仍然保持订阅状态
        assert manager.is_subscribed("BTC/TAKER") is True
    
    @pytest.mark.asyncio
    async def test_handle_unsubscribe_request_with_future_targets(
        self, 
        manager, 
        mock_subscribe_callback,
        mock_unsubscribe_callback
    ):
        """
        测试取消订阅时存在未来目标
        
        需求：24.6 - 订阅数从 1 变为 0 但该交易对优先队列中仍有未来目标时保持币安订阅
        """
        # 设置回调，has_future_targets 返回 True
        manager.set_subscribe_callback(mock_subscribe_callback)
        manager.set_unsubscribe_callback(mock_unsubscribe_callback)
        manager.set_has_future_targets_callback(MagicMock(return_value=True))
        
        # 订阅
        await manager.handle_subscribe_request("BTC/TAKER")
        
        # 触发取消订阅
        result = await manager.handle_unsubscribe_request("BTC/TAKER")
        
        assert result is True
        # 不应该启动倒计时
        assert manager.is_countdown_active("BTC/TAKER") is False
        # 应该保持订阅
        assert manager.is_subscribed("BTC/TAKER") is True
        # 取消订阅回调不应该被调用
        mock_unsubscribe_callback.assert_not_called()
    
    @pytest.mark.asyncio
    async def test_handle_unsubscribe_request_without_future_targets(
        self, 
        manager, 
        mock_subscribe_callback,
        mock_unsubscribe_callback,
        mock_has_future_targets_callback
    ):
        """
        测试取消订阅时不存在未来目标
        
        需求：24.5 - 订阅数从 1 变为 0 且该交易对优先队列为空时启动 60 秒倒计时
        """
        manager.set_subscribe_callback(mock_subscribe_callback)
        manager.set_unsubscribe_callback(mock_unsubscribe_callback)
        manager.set_has_future_targets_callback(mock_has_future_targets_callback)
        
        # 订阅
        await manager.handle_subscribe_request("BTC/TAKER")
        
        # 触发取消订阅
        result = await manager.handle_unsubscribe_request("BTC/TAKER")
        
        assert result is True
        # 应该启动倒计时
        assert manager.is_countdown_active("BTC/TAKER") is True
    
    @pytest.mark.asyncio
    async def test_countdown_executes_unsubscribe(
        self, 
        manager, 
        mock_subscribe_callback,
        mock_unsubscribe_callback,
        mock_has_future_targets_callback
    ):
        """
        测试倒计时结束后执行取消订阅
        
        需求：24.8 - 60 秒倒计时结束且订阅数仍为 0 时发送 UNSUBSCRIBE 消息
        """
        manager.set_subscribe_callback(mock_subscribe_callback)
        manager.set_unsubscribe_callback(mock_unsubscribe_callback)
        manager.set_has_future_targets_callback(mock_has_future_targets_callback)
        
        # 订阅
        await manager.handle_subscribe_request("BTC/TAKER")
        
        # 触发取消订阅
        await manager.handle_unsubscribe_request("BTC/TAKER")
        
        # 等待倒计时结束（1 秒 + 一些缓冲时间）
        await asyncio.sleep(1.5)
        
        # 取消订阅回调应该被调用
        mock_unsubscribe_callback.assert_called_once_with("BTC/TAKER")
        
        # 应该不再订阅
        assert manager.is_subscribed("BTC/TAKER") is False
    
    @pytest.mark.asyncio
    async def test_subscribe_callback_failure(
        self, 
        manager
    ):
        """测试订阅回调失败"""
        failed_callback = AsyncMock(return_value=False)
        manager.set_subscribe_callback(failed_callback)
        
        result = await manager.handle_subscribe_request("BTC/TAKER")
        
        assert result is False
        assert manager.is_subscribed("BTC/TAKER") is False
    
    @pytest.mark.asyncio
    async def test_subscribe_callback_exception(
        self, 
        manager
    ):
        """测试订阅回调抛出异常"""
        error_callback = AsyncMock(side_effect=Exception("Connection error"))
        manager.set_subscribe_callback(error_callback)
        
        result = await manager.handle_subscribe_request("BTC/TAKER")
        
        assert result is False
        assert manager.is_subscribed("BTC/TAKER") is False
    
    @pytest.mark.asyncio
    async def test_no_subscribe_callback_set(
        self, 
        manager
    ):
        """测试未设置订阅回调"""
        result = await manager.handle_subscribe_request("BTC/TAKER")
        
        assert result is False
    
    @pytest.mark.asyncio
    async def test_get_subscribed_symbols(
        self, 
        manager, 
        mock_subscribe_callback
    ):
        """测试获取已订阅的交易对列表"""
        manager.set_subscribe_callback(mock_subscribe_callback)
        
        await manager.handle_subscribe_request("BTC/TAKER")
        await manager.handle_subscribe_request("ETH/TAKER")
        
        symbols = manager.get_subscribed_symbols()
        
        assert "BTC/TAKER" in symbols
        assert "ETH/TAKER" in symbols
        assert len(symbols) == 2
    
    @pytest.mark.asyncio
    async def test_get_stats(
        self, 
        manager, 
        mock_subscribe_callback,
        mock_unsubscribe_callback,
        mock_has_future_targets_callback
    ):
        """测试获取统计信息"""
        manager.set_subscribe_callback(mock_subscribe_callback)
        manager.set_unsubscribe_callback(mock_unsubscribe_callback)
        manager.set_has_future_targets_callback(mock_has_future_targets_callback)
        
        await manager.handle_subscribe_request("BTC/TAKER")
        await manager.handle_subscribe_request("ETH/TAKER")
        await manager.handle_unsubscribe_request("ETH/TAKER")
        
        stats = manager.get_stats()
        
        assert stats["total_symbols"] == 2
        assert stats["subscribed_count"] == 2  # ETH/TAKER 还在倒计时中
        assert stats["countdown_count"] == 1
    
    @pytest.mark.asyncio
    async def test_cleanup(
        self, 
        manager, 
        mock_subscribe_callback,
        mock_unsubscribe_callback,
        mock_has_future_targets_callback
    ):
        """测试清理功能"""
        manager.set_subscribe_callback(mock_subscribe_callback)
        manager.set_unsubscribe_callback(mock_unsubscribe_callback)
        manager.set_has_future_targets_callback(mock_has_future_targets_callback)
        
        await manager.handle_subscribe_request("BTC/TAKER")
        await manager.handle_subscribe_request("ETH/TAKER")
        await manager.handle_unsubscribe_request("ETH/TAKER")
        
        await manager.cleanup()
        
        # 所有订阅应该被清理
        assert len(manager.get_subscribed_symbols()) == 0
        # 取消订阅回调应该被调用
        assert mock_unsubscribe_callback.call_count >= 1
    
    @pytest.mark.asyncio
    async def test_handle_unsubscribe_not_subscribed(
        self, 
        manager
    ):
        """测试取消订阅未订阅的交易对"""
        result = await manager.handle_unsubscribe_request("BTC/TAKER")
        
        # 应该返回成功（无操作）
        assert result is True
    
    @pytest.mark.asyncio
    async def test_multiple_unsubscribe_requests(
        self, 
        manager, 
        mock_subscribe_callback,
        mock_unsubscribe_callback,
        mock_has_future_targets_callback
    ):
        """测试多次取消订阅请求"""
        manager.set_subscribe_callback(mock_subscribe_callback)
        manager.set_unsubscribe_callback(mock_unsubscribe_callback)
        manager.set_has_future_targets_callback(mock_has_future_targets_callback)
        
        await manager.handle_subscribe_request("BTC/TAKER")
        
        # 多次取消订阅请求
        await manager.handle_unsubscribe_request("BTC/TAKER")
        await manager.handle_unsubscribe_request("BTC/TAKER")
        await manager.handle_unsubscribe_request("BTC/TAKER")
        
        # 应该只有一个倒计时任务
        state = manager.get_subscription_state("BTC/TAKER")
        assert state is not None
        assert manager.is_countdown_active("BTC/TAKER") is True


class TestSubscriptionManagerIntegration:
    """集成测试"""
    
    @pytest.mark.asyncio
    async def test_full_subscribe_unsubscribe_cycle(self):
        """测试完整的订阅-取消订阅周期"""
        subscribe_calls = []
        unsubscribe_calls = []
        
        async def subscribe_callback(symbol):
            subscribe_calls.append(symbol)
            return True
        
        async def unsubscribe_callback(symbol):
            unsubscribe_calls.append(symbol)
            return True
        
        def has_future_targets_callback(symbol):
            return False
        
        manager = SubscriptionManager(countdown_seconds=1)
        manager.set_subscribe_callback(subscribe_callback)
        manager.set_unsubscribe_callback(unsubscribe_callback)
        manager.set_has_future_targets_callback(has_future_targets_callback)
        
        # 订阅
        await manager.handle_subscribe_request("BTC/TAKER")
        assert "BTC/TAKER" in subscribe_calls
        assert manager.is_subscribed("BTC/TAKER") is True
        
        # 取消订阅
        await manager.handle_unsubscribe_request("BTC/TAKER")
        assert manager.is_countdown_active("BTC/TAKER") is True
        
        # 等待倒计时结束
        await asyncio.sleep(1.5)
        
        assert "BTC/TAKER" in unsubscribe_calls
        assert manager.is_subscribed("BTC/TAKER") is False
    
    @pytest.mark.asyncio
    async def test_subscribe_during_countdown_prevents_unsubscribe(self):
        """测试倒计时期间订阅阻止取消订阅"""
        unsubscribe_calls = []
        
        async def subscribe_callback(symbol):
            return True
        
        async def unsubscribe_callback(symbol):
            unsubscribe_calls.append(symbol)
            return True
        
        def has_future_targets_callback(symbol):
            return False
        
        manager = SubscriptionManager(countdown_seconds=2)
        manager.set_subscribe_callback(subscribe_callback)
        manager.set_unsubscribe_callback(unsubscribe_callback)
        manager.set_has_future_targets_callback(has_future_targets_callback)
        
        # 订阅
        await manager.handle_subscribe_request("BTC/TAKER")
        
        # 取消订阅（启动倒计时）
        await manager.handle_unsubscribe_request("BTC/TAKER")
        assert manager.is_countdown_active("BTC/TAKER") is True
        
        # 在倒计时期间重新订阅
        await asyncio.sleep(0.5)
        await manager.handle_subscribe_request("BTC/TAKER")
        
        # 倒计时应该被取消
        assert manager.is_countdown_active("BTC/TAKER") is False
        
        # 等待原倒计时时间过去
        await asyncio.sleep(2)
        
        # 取消订阅回调不应该被调用
        assert len(unsubscribe_calls) == 0
        assert manager.is_subscribed("BTC/TAKER") is True
