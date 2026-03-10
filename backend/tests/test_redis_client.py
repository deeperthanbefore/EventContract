"""
Redis 客户端单元测试

测试 RedisClient 类的连接、读写、删除操作和降级行为
"""
import pytest
import pytest_asyncio
from unittest.mock import AsyncMock, MagicMock, patch
import redis.asyncio as redis

import sys
sys.path.insert(0, '/app')

from redis_client import RedisClient


@pytest_asyncio.fixture
async def redis_client():
    """创建 Redis 客户端实例用于测试"""
    client = RedisClient()
    yield client
    # 清理
    if client._client:
        await client.close()


class TestRedisClientConnection:
    """测试 Redis 连接相关功能"""
    
    @pytest.mark.asyncio
    async def test_connect_success(self, redis_client):
        """
        测试成功连接 Redis
        
        验证：
        - 连接成功返回 True
        - is_connected 属性为 True
        - 客户端实例不为 None
        """
        with patch('redis.asyncio.from_url') as mock_from_url:
            # Mock Redis 客户端
            mock_redis = AsyncMock()
            mock_redis.ping = AsyncMock(return_value=True)
            # from_url 返回协程，需要 await
            mock_from_url.return_value = mock_redis
            
            # 执行连接
            result = await redis_client.connect()
            
            # 验证
            assert result is True
            assert redis_client.is_connected is True
            assert redis_client._client is not None
            mock_redis.ping.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_connect_failure_connection_error(self, redis_client):
        """
        **Property 9: Redis 连接失败降级**
        **Validates: Requirements 1.3, 6.1, 6.4**
        
        测试 Redis 连接失败时的降级行为（ConnectionError）
        
        验证：
        - 连接失败返回 False
        - is_connected 属性为 False
        - 客户端实例为 None
        - 不抛出异常（优雅降级）
        """
        with patch('redis.asyncio.from_url') as mock_from_url:
            # Mock 连接失败
            mock_from_url.side_effect = redis.ConnectionError("Connection refused")
            
            # 执行连接（不应抛出异常）
            result = await redis_client.connect()
            
            # 验证降级行为
            assert result is False
            assert redis_client.is_connected is False
            assert redis_client._client is None
    
    @pytest.mark.asyncio
    async def test_connect_failure_timeout_error(self, redis_client):
        """
        测试 Redis 连接超时时的降级行为
        
        验证：
        - 连接超时返回 False
        - is_connected 属性为 False
        - 不抛出异常（优雅降级）
        """
        with patch('redis.asyncio.from_url') as mock_from_url:
            # Mock 连接超时
            mock_from_url.side_effect = redis.TimeoutError("Connection timeout")
            
            # 执行连接
            result = await redis_client.connect()
            
            # 验证降级行为
            assert result is False
            assert redis_client.is_connected is False
            assert redis_client._client is None
    
    @pytest.mark.asyncio
    async def test_close_connection(self, redis_client):
        """
        测试关闭 Redis 连接
        
        验证：
        - 关闭后 is_connected 为 False
        - 客户端实例为 None
        """
        with patch('redis.asyncio.from_url') as mock_from_url:
            # Mock Redis 客户端
            mock_redis = AsyncMock()
            mock_redis.ping = AsyncMock()
            mock_redis.aclose = AsyncMock()
            mock_from_url.return_value = mock_redis
            
            # 连接
            await redis_client.connect()
            assert redis_client.is_connected is True
            
            # 关闭连接
            await redis_client.close()
            
            # 验证
            assert redis_client.is_connected is False
            assert redis_client._client is None
            mock_redis.aclose.assert_called_once()


class TestRedisClientOperations:
    """测试 Redis 读写删除操作"""
    
    @pytest_asyncio.fixture
    async def connected_redis_client(self, redis_client):
        """创建已连接的 Redis 客户端"""
        with patch('redis.asyncio.from_url') as mock_from_url:
            mock_redis = AsyncMock()
            mock_redis.ping = AsyncMock()
            mock_from_url.return_value = mock_redis
            
            await redis_client.connect()
            yield redis_client
    
    @pytest.mark.asyncio
    async def test_get_existing_key(self, connected_redis_client):
        """
        测试读取存在的键
        
        验证：
        - 成功返回缓存值
        """
        # Mock get 方法
        connected_redis_client._client.get = AsyncMock(return_value="test_value")
        
        # 执行读取
        result = await connected_redis_client.get("test_key")
        
        # 验证
        assert result == "test_value"
        connected_redis_client._client.get.assert_called_once_with("test_key")
    
    @pytest.mark.asyncio
    async def test_get_nonexistent_key(self, connected_redis_client):
        """
        测试读取不存在的键
        
        验证：
        - 返回 None
        """
        # Mock get 方法返回 None
        connected_redis_client._client.get = AsyncMock(return_value=None)
        
        # 执行读取
        result = await connected_redis_client.get("nonexistent_key")
        
        # 验证
        assert result is None
    
    @pytest.mark.asyncio
    async def test_get_when_disconnected(self, redis_client):
        """
        测试断开连接时读取操作的降级行为
        
        验证：
        - 返回 None（不抛出异常）
        """
        # 确保未连接
        redis_client._connected = False
        redis_client._client = None
        
        # 执行读取
        result = await redis_client.get("test_key")
        
        # 验证降级行为
        assert result is None
    
    @pytest.mark.asyncio
    async def test_get_redis_error(self, connected_redis_client):
        """
        测试读取操作发生 Redis 错误时的降级行为
        
        验证：
        - 返回 None（不抛出异常）
        """
        # Mock get 方法抛出 RedisError
        connected_redis_client._client.get = AsyncMock(
            side_effect=redis.RedisError("Redis error")
        )
        
        # 执行读取
        result = await connected_redis_client.get("test_key")
        
        # 验证降级行为
        assert result is None
    
    @pytest.mark.asyncio
    async def test_set_with_expire(self, connected_redis_client):
        """
        测试设置键值和过期时间
        
        验证：
        - 成功返回 True
        - 调用 set 方法时传入正确的参数
        """
        # Mock set 方法
        connected_redis_client._client.set = AsyncMock()
        
        # 执行设置
        result = await connected_redis_client.set("test_key", "test_value", 3600)
        
        # 验证
        assert result is True
        connected_redis_client._client.set.assert_called_once_with(
            "test_key", "test_value", ex=3600
        )
    
    @pytest.mark.asyncio
    async def test_set_when_disconnected(self, redis_client):
        """
        测试断开连接时写入操作的降级行为
        
        验证：
        - 返回 False（不抛出异常）
        """
        # 确保未连接
        redis_client._connected = False
        redis_client._client = None
        
        # 执行写入
        result = await redis_client.set("test_key", "test_value", 3600)
        
        # 验证降级行为
        assert result is False
    
    @pytest.mark.asyncio
    async def test_set_redis_error(self, connected_redis_client):
        """
        测试写入操作发生 Redis 错误时的降级行为
        
        验证：
        - 返回 False（不抛出异常）
        """
        # Mock set 方法抛出 RedisError
        connected_redis_client._client.set = AsyncMock(
            side_effect=redis.RedisError("Redis error")
        )
        
        # 执行写入
        result = await connected_redis_client.set("test_key", "test_value", 3600)
        
        # 验证降级行为
        assert result is False
    
    @pytest.mark.asyncio
    async def test_delete_key(self, connected_redis_client):
        """
        测试删除键
        
        验证：
        - 成功返回 True
        """
        # Mock delete 方法
        connected_redis_client._client.delete = AsyncMock()
        
        # 执行删除
        result = await connected_redis_client.delete("test_key")
        
        # 验证
        assert result is True
        connected_redis_client._client.delete.assert_called_once_with("test_key")
    
    @pytest.mark.asyncio
    async def test_delete_when_disconnected(self, redis_client):
        """
        测试断开连接时删除操作的降级行为
        
        验证：
        - 返回 False（不抛出异常）
        """
        # 确保未连接
        redis_client._connected = False
        redis_client._client = None
        
        # 执行删除
        result = await redis_client.delete("test_key")
        
        # 验证降级行为
        assert result is False
    
    @pytest.mark.asyncio
    async def test_delete_pattern(self, connected_redis_client):
        """
        测试按模式删除缓存键
        
        验证：
        - 返回删除的键数量
        - 正确调用 scan_iter 和 delete
        """
        # Mock scan_iter 返回匹配的键
        async def mock_scan_iter(match):
            for key in ["key1", "key2", "key3"]:
                yield key
        
        connected_redis_client._client.scan_iter = mock_scan_iter
        connected_redis_client._client.delete = AsyncMock(return_value=3)
        
        # 执行按模式删除
        result = await connected_redis_client.delete_pattern("test:*")
        
        # 验证
        assert result == 3
        connected_redis_client._client.delete.assert_called_once_with(
            "key1", "key2", "key3"
        )
    
    @pytest.mark.asyncio
    async def test_delete_pattern_no_matches(self, connected_redis_client):
        """
        测试按模式删除时没有匹配的键
        
        验证：
        - 返回 0
        - 不调用 delete 方法
        """
        # Mock scan_iter 返回空
        async def mock_scan_iter(match):
            return
            yield  # 使其成为异步生成器
        
        connected_redis_client._client.scan_iter = mock_scan_iter
        connected_redis_client._client.delete = AsyncMock()
        
        # 执行按模式删除
        result = await connected_redis_client.delete_pattern("test:*")
        
        # 验证
        assert result == 0
        connected_redis_client._client.delete.assert_not_called()
    
    @pytest.mark.asyncio
    async def test_delete_pattern_when_disconnected(self, redis_client):
        """
        测试断开连接时按模式删除的降级行为
        
        验证：
        - 返回 0（不抛出异常）
        """
        # 确保未连接
        redis_client._connected = False
        redis_client._client = None
        
        # 执行按模式删除
        result = await redis_client.delete_pattern("test:*")
        
        # 验证降级行为
        assert result == 0
