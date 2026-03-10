"""
Tests for Redis Pub/Sub Listener Module

测试 Redis 监听器的功能：
- 连接和断开 Redis
- 订阅和处理消息
- 回调函数调用
- 重连机制

需求：4.1-4.9
"""

import asyncio
import json
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime, timezone

from config import settings
from redis_listener import (
    RedisListener,
    CHANNEL_PRICE_TARGETS_UPDATE,
    CHANNEL_SUBSCRIPTION_REQUEST_PREFIX,
    CHANNEL_SUBSCRIPTION_CANCEL_PREFIX
)


class TestRedisListener:
    """Redis 监听器单元测试"""
    
    @pytest.fixture
    def listener(self):
        """创建测试用的 Redis 监听器实例"""
        return RedisListener(redis_url="redis://localhost:6379/0")
    
    @pytest.fixture
    def mock_callbacks(self):
        """创建模拟回调函数"""
        return {
            "on_price_targets_update": AsyncMock(),
            "on_subscription_request": AsyncMock(),
            "on_subscription_cancel": AsyncMock()
        }
    
    def test_init(self, listener):
        """测试初始化"""
        assert listener._redis_url == "redis://localhost:6379/0"
        assert listener._redis_client is None
        assert listener._pubsub is None
        assert listener._running is False
    
    def test_set_callbacks(self, listener, mock_callbacks):
        """测试设置回调函数"""
        listener.set_on_price_targets_update(mock_callbacks["on_price_targets_update"])
        listener.set_on_subscription_request(mock_callbacks["on_subscription_request"])
        listener.set_on_subscription_cancel(mock_callbacks["on_subscription_cancel"])
        
        assert listener._on_price_targets_update == mock_callbacks["on_price_targets_update"]
        assert listener._on_subscription_request == mock_callbacks["on_subscription_request"]
        assert listener._on_subscription_cancel == mock_callbacks["on_subscription_cancel"]
    
    @pytest.mark.asyncio
    async def test_connect_uses_redis_connection_pool_limits(self, listener):
        """测试连接 Redis 时使用连接池限制参数。"""
        mock_pubsub = AsyncMock()
        mock_client = AsyncMock()
        mock_client.ping = AsyncMock()
        mock_client.pubsub = MagicMock(return_value=mock_pubsub)

        with patch("redis_listener.redis.from_url", return_value=mock_client) as mock_from_url:
            await listener.connect()

        kwargs = mock_from_url.call_args.kwargs
        assert kwargs["max_connections"] == settings.REDIS_MAX_CONNECTIONS
        assert kwargs["health_check_interval"] == settings.REDIS_HEALTH_CHECK_INTERVAL
        assert kwargs["retry_on_timeout"] == settings.REDIS_RETRY_ON_TIMEOUT

    @pytest.mark.asyncio
    async def test_handle_price_targets_update_create(self, listener, mock_callbacks):
        """
        测试处理价格目标创建消息
        
        需求：4.2 - 解析 JSON 消息获取 symbol 和 action
        需求：4.3 - action 为 "create" 时重新加载指定交易对的活跃价格目标
        """
        listener.set_on_price_targets_update(mock_callbacks["on_price_targets_update"])
        
        # 模拟 create 消息
        data = json.dumps({"symbol": "BTC/TAKER", "action": "create"})
        await listener._handle_price_targets_update(data)
        
        mock_callbacks["on_price_targets_update"].assert_called_once_with("BTC/TAKER", "create")
    
    @pytest.mark.asyncio
    async def test_handle_price_targets_update_update(self, listener, mock_callbacks):
        """
        测试处理价格目标更新消息
        
        需求：4.3 - action 为 "update" 时重新加载指定交易对的活跃价格目标
        """
        listener.set_on_price_targets_update(mock_callbacks["on_price_targets_update"])
        
        # 模拟 update 消息
        data = json.dumps({"symbol": "ETH/TAKER", "action": "update"})
        await listener._handle_price_targets_update(data)
        
        mock_callbacks["on_price_targets_update"].assert_called_once_with("ETH/TAKER", "update")
    
    @pytest.mark.asyncio
    async def test_handle_price_targets_update_delete(self, listener, mock_callbacks):
        """
        测试处理价格目标删除消息
        
        需求：4.4 - action 为 "delete" 时从内存中移除指定交易对的对应价格目标
        """
        listener.set_on_price_targets_update(mock_callbacks["on_price_targets_update"])
        
        # 模拟 delete 消息
        data = json.dumps({"symbol": "BTC/TAKER", "action": "delete"})
        await listener._handle_price_targets_update(data)
        
        mock_callbacks["on_price_targets_update"].assert_called_once_with("BTC/TAKER", "delete")
    
    @pytest.mark.asyncio
    async def test_handle_price_targets_update_invalid_json(self, listener, mock_callbacks):
        """测试处理无效 JSON 消息"""
        listener.set_on_price_targets_update(mock_callbacks["on_price_targets_update"])
        
        # 模拟无效 JSON
        await listener._handle_price_targets_update("invalid json")
        
        # 回调不应被调用
        mock_callbacks["on_price_targets_update"].assert_not_called()
    
    @pytest.mark.asyncio
    async def test_handle_price_targets_update_missing_fields(self, listener, mock_callbacks):
        """测试处理缺少字段的消息"""
        listener.set_on_price_targets_update(mock_callbacks["on_price_targets_update"])
        
        # 缺少 action 字段
        data = json.dumps({"symbol": "BTC/TAKER"})
        await listener._handle_price_targets_update(data)
        
        # 回调不应被调用
        mock_callbacks["on_price_targets_update"].assert_not_called()
    
    @pytest.mark.asyncio
    async def test_handle_subscription_request(self, listener, mock_callbacks):
        """
        测试处理订阅请求消息
        
        需求：4.5 - 检查是否已存在订阅，如不存在则创建币安 WebSocket 订阅
        """
        listener.set_on_subscription_request(mock_callbacks["on_subscription_request"])
        
        await listener._handle_subscription_request("BTC/TAKER", "")
        
        mock_callbacks["on_subscription_request"].assert_called_once_with("BTC/TAKER")
    
    @pytest.mark.asyncio
    async def test_handle_subscription_cancel(self, listener, mock_callbacks):
        """
        测试处理取消订阅请求消息
        
        需求：4.6 - 检查订阅数，调用优先队列查询函数检查该交易对是否存在价格目标
        """
        listener.set_on_subscription_cancel(mock_callbacks["on_subscription_cancel"])
        
        await listener._handle_subscription_cancel("ETH/TAKER", "")
        
        mock_callbacks["on_subscription_cancel"].assert_called_once_with("ETH/TAKER")
    
    @pytest.mark.asyncio
    async def test_handle_message_price_targets_update(self, listener, mock_callbacks):
        """测试处理 price_targets_update 频道消息"""
        listener.set_on_price_targets_update(mock_callbacks["on_price_targets_update"])
        
        message = {
            "type": "message",
            "channel": CHANNEL_PRICE_TARGETS_UPDATE,
            "data": json.dumps({"symbol": "BTC/TAKER", "action": "create"})
        }
        
        await listener._handle_message(message)
        
        mock_callbacks["on_price_targets_update"].assert_called_once_with("BTC/TAKER", "create")
    
    @pytest.mark.asyncio
    async def test_handle_message_subscription_request_pattern(self, listener, mock_callbacks):
        """测试处理 subscription_request:* 模式消息"""
        listener.set_on_subscription_request(mock_callbacks["on_subscription_request"])
        
        message = {
            "type": "pmessage",
            "pattern": f"{CHANNEL_SUBSCRIPTION_REQUEST_PREFIX}*",
            "channel": f"{CHANNEL_SUBSCRIPTION_REQUEST_PREFIX}BTC/TAKER",
            "data": ""
        }
        
        await listener._handle_message(message)
        
        mock_callbacks["on_subscription_request"].assert_called_once_with("BTC/TAKER")
    
    @pytest.mark.asyncio
    async def test_handle_message_subscription_cancel_pattern(self, listener, mock_callbacks):
        """测试处理 subscription_cancel:* 模式消息"""
        listener.set_on_subscription_cancel(mock_callbacks["on_subscription_cancel"])
        
        message = {
            "type": "pmessage",
            "pattern": f"{CHANNEL_SUBSCRIPTION_CANCEL_PREFIX}*",
            "channel": f"{CHANNEL_SUBSCRIPTION_CANCEL_PREFIX}ETH/TAKER",
            "data": ""
        }
        
        await listener._handle_message(message)
        
        mock_callbacks["on_subscription_cancel"].assert_called_once_with("ETH/TAKER")
    
    @pytest.mark.asyncio
    async def test_callback_error_handling(self, listener):
        """
        测试回调函数错误处理
        
        需求：4.9 - 重新加载失败时保留现有缓存并记录错误
        """
        # 创建会抛出异常的回调
        error_callback = AsyncMock(side_effect=Exception("Test error"))
        listener.set_on_price_targets_update(error_callback)
        
        # 应该不会抛出异常
        data = json.dumps({"symbol": "BTC/TAKER", "action": "create"})
        await listener._handle_price_targets_update(data)
        
        # 回调应该被调用
        error_callback.assert_called_once()
    
    def test_is_connected_false_initially(self, listener):
        """测试初始状态下 is_connected 为 False"""
        assert listener.is_connected is False
    
    def test_is_running_false_initially(self, listener):
        """测试初始状态下 is_running 为 False"""
        assert listener.is_running is False
    
    def test_get_stats(self, listener):
        """测试获取统计信息"""
        stats = listener.get_stats()
        
        assert "connected" in stats
        assert "running" in stats
        assert "retry_count" in stats
        assert "redis_url" in stats
        assert stats["connected"] is False
        assert stats["running"] is False
        assert stats["retry_count"] == 0
    
    @pytest.mark.asyncio
    async def test_handle_message_invalid_type(self, listener):
        """测试处理无效类型的消息"""
        # 应该不会抛出异常
        message = {
            "type": "invalid_type",
            "channel": CHANNEL_PRICE_TARGETS_UPDATE,
            "data": json.dumps({"symbol": "BTC/TAKER", "action": "create"})
        }
        
        await listener._handle_message(message)
    
    @pytest.mark.asyncio
    async def test_handle_disconnect(self, listener):
        """测试处理断开连接"""
        # 设置运行状态为 True
        listener._running = True
        
        # 模拟 _reconnect 方法
        with patch.object(listener, '_reconnect') as mock_reconnect:
            await listener._handle_disconnect()
            mock_reconnect.assert_called_once()


class TestRedisListenerIntegration:
    """Redis 监听器集成测试（需要 Redis 服务）"""
    
    @pytest.fixture
    def listener(self):
        """创建测试用的 Redis 监听器实例"""
        # 在 Docker 网络中使用 redis 服务名
        return RedisListener(redis_url="redis://redis:6379/0")
    
    @pytest.mark.asyncio
    async def test_connect_and_disconnect(self, listener):
        """测试连接和断开 Redis"""
        await listener.connect()
        assert listener.is_connected is True
        
        await listener.disconnect()
        assert listener.is_connected is False
    
    @pytest.mark.asyncio
    async def test_start_and_stop(self, listener):
        """测试启动和停止监听器"""
        await listener.start()
        assert listener.is_running is True
        
        await listener.stop()
        assert listener.is_running is False


class TestChannelConstants:
    """测试频道常量"""
    
    def test_channel_price_targets_update(self):
        """测试价格目标更新频道名称"""
        assert CHANNEL_PRICE_TARGETS_UPDATE == "price_targets_update"
    
    def test_channel_subscription_request_prefix(self):
        """测试订阅请求频道前缀"""
        assert CHANNEL_SUBSCRIPTION_REQUEST_PREFIX == "subscription_request:"
    
    def test_channel_subscription_cancel_prefix(self):
        """测试取消订阅频道前缀"""
        assert CHANNEL_SUBSCRIPTION_CANCEL_PREFIX == "subscription_cancel:"
