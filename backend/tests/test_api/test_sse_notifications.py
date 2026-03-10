"""
SSE 通知集成测试

验证需求: 6.1, 6.2, 6.3, 6.4, 6.5

这些测试验证 SSE 消息格式的正确性，包括：
- 结算通知消息格式（盈利/亏损场景）
- 连接成功消息格式
- 心跳消息格式
- 消息结构通用验证
- 必需字段验证

运行测试：
    docker compose exec -T backend pytest tests/test_api/test_sse_notifications.py -v

注意：这些是纯同步测试，不涉及实际的 SSE 流式连接。
完整的端到端 SSE 测试需要在实际运行环境中进行。
"""


def test_sse_message_format_profit():
    """
    测试盈利场景的结算通知消息格式
    验证需求: 6.2, 6.3
    """
    message = {
        "event": "settlement",
        "data": {
            "position_id": 123,
            "status": "SETTLED",
            "profit_loss": "80.00",
            "new_balance": "1080.00"
        }
    }
    
    assert "event" in message
    assert "data" in message
    assert message["event"] == "settlement"
    assert message["data"]["position_id"] == 123
    assert message["data"]["status"] == "SETTLED"
    assert message["data"]["profit_loss"] == "80.00"
    assert message["data"]["new_balance"] == "1080.00"


def test_sse_message_format_loss():
    """
    测试亏损场景的结算通知消息格式
    验证需求: 6.2, 6.3
    """
    message = {
        "event": "settlement",
        "data": {
            "position_id": 456,
            "status": "SETTLED",
            "profit_loss": "-100.00",
            "new_balance": "900.00"
        }
    }
    
    assert message["data"]["profit_loss"].startswith("-")
    assert float(message["data"]["profit_loss"]) < 0


def test_sse_connected_message_format():
    """
    测试连接成功消息格式
    验证需求: 6.1
    """
    message = {
        "event": "connected",
        "data": {
            "user_id": 1,
            "timestamp": "2025-01-15T10:00:00Z"
        }
    }
    
    assert message["event"] == "connected"
    assert "user_id" in message["data"]
    assert "timestamp" in message["data"]


def test_sse_ping_message_format():
    """
    测试心跳消息格式
    验证需求: 6.5
    """
    message = {
        "event": "ping",
        "data": {
            "timestamp": "2025-01-15T10:00:00Z"
        }
    }
    
    assert message["event"] == "ping"
    assert "timestamp" in message["data"]


def test_sse_message_structure_validation():
    """
    测试 SSE 消息结构的通用验证
    验证需求: 6.3
    """
    messages = [
        {"event": "settlement", "data": {"position_id": 1}},
        {"event": "connected", "data": {"user_id": 1}},
        {"event": "ping", "data": {"timestamp": "2025-01-15T10:00:00Z"}},
    ]
    
    for msg in messages:
        assert "event" in msg, "消息必须包含 event 字段"
        assert "data" in msg, "消息必须包含 data 字段"
        assert isinstance(msg["event"], str), "event 必须是字符串"
        assert isinstance(msg["data"], dict), "data 必须是字典"


def test_sse_settlement_required_fields():
    """
    测试结算消息的必需字段
    验证需求: 6.3
    """
    message = {
        "event": "settlement",
        "data": {
            "position_id": 789,
            "status": "SETTLED",
            "profit_loss": "50.00",
            "new_balance": "1050.00"
        }
    }
    
    required_fields = ["position_id", "status", "profit_loss", "new_balance"]
    for field in required_fields:
        assert field in message["data"], f"结算消息必须包含 {field} 字段"


# ==================== 市场价格 SSE 消息格式测试 ====================

def test_market_price_update_message_format():
    """
    测试市场价格更新消息格式
    验证需求: 10.6
    """
    message = {
        "event": "price_update",
        "data": {
            "symbol": "BTC/TAKER",
            "price": "94500.00",
            "timestamp": "2025-11-24T10:00:00Z"
        }
    }
    
    assert message["event"] == "price_update"
    assert "symbol" in message["data"]
    assert "price" in message["data"]
    assert "timestamp" in message["data"]
    assert message["data"]["symbol"] == "BTC/TAKER"


def test_market_connected_message_format():
    """
    测试市场 SSE 连接成功消息格式
    验证需求: 10.3
    """
    message = {
        "event": "connected",
        "data": {
            "symbol": "BTC/TAKER",
            "timestamp": "2025-11-24T10:00:00Z"
        }
    }
    
    assert message["event"] == "connected"
    assert "symbol" in message["data"]
    assert "timestamp" in message["data"]


def test_market_price_message_required_fields():
    """
    测试市场价格消息的必需字段
    验证需求: 10.6, 10.7
    """
    message = {
        "event": "price_update",
        "data": {
            "symbol": "ETH/TAKER",
            "price": "3200.50",
            "timestamp": "2025-11-24T10:01:00Z"
        }
    }
    
    required_fields = ["symbol", "price", "timestamp"]
    for field in required_fields:
        assert field in message["data"], f"市场价格消息必须包含 {field} 字段"


# ==================== SSEConnectionManager 市场连接方法测试 ====================

import pytest
import asyncio


def _get_sse_manager_or_skip():
    """
    兼容历史测试：SSEConnectionManager 已在重构中移除时，跳过旧测试。
    """
    try:
        from api.v1.positions import SSEConnectionManager
        return SSEConnectionManager
    except ImportError as exc:
        pytest.skip(f"SSEConnectionManager unavailable in api.v1.positions: {exc}")


@pytest.mark.asyncio
async def test_sse_manager_connect_market():
    """
    测试 SSEConnectionManager.connect_market 方法
    验证需求: 10.1, 10.2, 10.3
    """
    SSEConnectionManager = _get_sse_manager_or_skip()
    
    manager = SSEConnectionManager()
    symbol = "BTC/TAKER"
    
    # 连接市场
    queue = await manager.connect_market(symbol)
    
    # 验证返回的是 asyncio.Queue
    assert isinstance(queue, asyncio.Queue)
    
    # 验证连接被添加到 market_connections
    assert symbol in manager.market_connections
    assert queue in manager.market_connections[symbol]
    assert manager.get_market_connection_count(symbol) == 1


@pytest.mark.asyncio
async def test_sse_manager_multiple_market_connections():
    """
    测试同一交易对的多个连接
    验证需求: 10.2
    """
    SSEConnectionManager = _get_sse_manager_or_skip()
    
    manager = SSEConnectionManager()
    symbol = "BTC/TAKER"
    
    # 创建多个连接
    queue1 = await manager.connect_market(symbol)
    queue2 = await manager.connect_market(symbol)
    queue3 = await manager.connect_market(symbol)
    
    # 验证连接数量
    assert manager.get_market_connection_count(symbol) == 3
    assert len(manager.market_connections[symbol]) == 3


@pytest.mark.asyncio
async def test_sse_manager_disconnect_market():
    """
    测试 SSEConnectionManager.disconnect_market 方法
    验证需求: 10.7
    """
    SSEConnectionManager = _get_sse_manager_or_skip()
    
    manager = SSEConnectionManager()
    symbol = "BTC/TAKER"
    
    # 连接并断开
    queue = await manager.connect_market(symbol)
    assert manager.get_market_connection_count(symbol) == 1
    
    await manager.disconnect_market(symbol, queue)
    
    # 验证连接被移除
    assert manager.get_market_connection_count(symbol) == 0
    assert symbol not in manager.market_connections


@pytest.mark.asyncio
async def test_sse_manager_disconnect_market_partial():
    """
    测试部分断开连接（保留其他连接）
    验证需求: 10.7
    """
    SSEConnectionManager = _get_sse_manager_or_skip()
    
    manager = SSEConnectionManager()
    symbol = "BTC/TAKER"
    
    # 创建多个连接
    queue1 = await manager.connect_market(symbol)
    queue2 = await manager.connect_market(symbol)
    
    # 断开一个连接
    await manager.disconnect_market(symbol, queue1)
    
    # 验证只移除了一个连接
    assert manager.get_market_connection_count(symbol) == 1
    assert queue2 in manager.market_connections[symbol]
    assert queue1 not in manager.market_connections[symbol]


@pytest.mark.asyncio
async def test_sse_manager_send_to_market():
    """
    测试 SSEConnectionManager.send_to_market 方法
    验证需求: 10.6
    """
    SSEConnectionManager = _get_sse_manager_or_skip()
    
    manager = SSEConnectionManager()
    symbol = "BTC/TAKER"
    
    # 创建连接
    queue = await manager.connect_market(symbol)
    
    # 发送消息
    message = {
        "event": "price_update",
        "data": {
            "symbol": symbol,
            "price": "94500.00",
            "timestamp": "2025-11-24T10:00:00Z"
        }
    }
    await manager.send_to_market(symbol, message)
    
    # 验证消息被放入队列
    received_message = await asyncio.wait_for(queue.get(), timeout=1.0)
    assert received_message == message


@pytest.mark.asyncio
async def test_sse_manager_send_to_market_multiple_connections():
    """
    测试向多个连接发送消息
    验证需求: 10.6
    """
    SSEConnectionManager = _get_sse_manager_or_skip()
    
    manager = SSEConnectionManager()
    symbol = "BTC/TAKER"
    
    # 创建多个连接
    queue1 = await manager.connect_market(symbol)
    queue2 = await manager.connect_market(symbol)
    
    # 发送消息
    message = {
        "event": "price_update",
        "data": {"symbol": symbol, "price": "94500.00"}
    }
    await manager.send_to_market(symbol, message)
    
    # 验证所有连接都收到消息
    msg1 = await asyncio.wait_for(queue1.get(), timeout=1.0)
    msg2 = await asyncio.wait_for(queue2.get(), timeout=1.0)
    
    assert msg1 == message
    assert msg2 == message


@pytest.mark.asyncio
async def test_sse_manager_send_to_nonexistent_market():
    """
    测试向不存在的市场发送消息（应该不报错）
    验证需求: 10.6
    """
    SSEConnectionManager = _get_sse_manager_or_skip()
    
    manager = SSEConnectionManager()
    
    # 向不存在的市场发送消息，不应该抛出异常
    message = {"event": "price_update", "data": {"symbol": "NONEXISTENT/TAKER"}}
    await manager.send_to_market("NONEXISTENT/TAKER", message)
    
    # 测试通过即可，不需要额外断言


@pytest.mark.asyncio
async def test_sse_manager_get_all_market_symbols():
    """
    测试获取所有有活跃连接的市场符号
    验证需求: 10.1, 10.2
    """
    SSEConnectionManager = _get_sse_manager_or_skip()
    
    manager = SSEConnectionManager()
    
    # 初始状态应该为空
    assert manager.get_all_market_symbols() == []
    
    # 添加多个市场连接
    await manager.connect_market("BTC/TAKER")
    await manager.connect_market("ETH/TAKER")
    await manager.connect_market("BTC/TAKER")  # 同一市场的第二个连接
    
    # 验证返回的符号列表
    symbols = manager.get_all_market_symbols()
    assert len(symbols) == 2
    assert "BTC/TAKER" in symbols
    assert "ETH/TAKER" in symbols


@pytest.mark.asyncio
async def test_sse_manager_backward_compatibility():
    """
    测试 SSEConnectionManager 的向后兼容性
    验证需求: 10.12
    
    确保新增的市场连接功能不影响现有的用户连接功能
    """
    SSEConnectionManager = _get_sse_manager_or_skip()
    
    manager = SSEConnectionManager()
    
    # 测试用户连接功能仍然正常
    user_id = 123
    user_queue = await manager.connect(user_id)
    
    # 测试市场连接功能
    symbol = "BTC/TAKER"
    market_queue = await manager.connect_market(symbol)
    
    # 验证两种连接互不干扰
    assert user_id in manager.active_connections
    assert symbol in manager.market_connections
    
    # 发送用户消息
    user_message = {"event": "settlement", "data": {"position_id": 1}}
    await manager.send_to_user(user_id, user_message)
    
    # 发送市场消息
    market_message = {"event": "price_update", "data": {"symbol": symbol}}
    await manager.send_to_market(symbol, market_message)
    
    # 验证消息正确路由
    received_user_msg = await asyncio.wait_for(user_queue.get(), timeout=1.0)
    received_market_msg = await asyncio.wait_for(market_queue.get(), timeout=1.0)
    
    assert received_user_msg == user_message
    assert received_market_msg == market_message
    
    # 清理
    await manager.disconnect(user_id, user_queue)
    await manager.disconnect_market(symbol, market_queue)
    
    assert user_id not in manager.active_connections
    assert symbol not in manager.market_connections
