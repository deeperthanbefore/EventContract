"""
Redis 客户端管理模块

提供 Redis 连接和操作的封装，支持优雅降级
"""
import logging
import socket
from typing import Optional
import redis.asyncio as redis
from config import settings

logger = logging.getLogger(__name__)


class RedisClient:
    """Redis 客户端封装类，提供缓存操作和优雅降级"""
    
    def __init__(self):
        """初始化 Redis 客户端"""
        self._client: Optional[redis.Redis] = None
        self._connected: bool = False
    
    async def connect(self) -> bool:
        """
        建立 Redis 连接

        如果连接失败，不抛出异常，而是记录警告并设置 _connected = False
        这样系统可以优雅降级到直接调用 API

        使用连接池配置优化并发场景：
        - max_connections: 最大连接数（默认50，支持高并发）
        - socket_keepalive: 保持连接活跃
        - health_check_interval: 定期健康检查

        Returns:
            bool: 连接是否成功
        """
        try:
            # 从配置获取 Redis URL，默认使用 DB 1（避免与 Celery 的 DB 0 冲突）
            redis_url = getattr(settings, 'REDIS_CACHE_URL', 'redis://redis:6379/1')

            # 从配置获取连接池参数
            max_connections = getattr(settings, 'REDIS_MAX_CONNECTIONS', 50)
            socket_connect_timeout = getattr(settings, 'REDIS_CONNECTION_TIMEOUT', 5)
            socket_timeout = getattr(settings, 'REDIS_OPERATION_TIMEOUT', 5)  # 增加超时时间避免阻塞
            health_check_interval = getattr(settings, 'REDIS_HEALTH_CHECK_INTERVAL', 30)

            # 创建 Redis 客户端（from_url 不是异步的）
            # 配置连接池优化并发性能
            self._client = redis.from_url(
                redis_url,
                encoding="utf-8",
                decode_responses=True,
                socket_connect_timeout=socket_connect_timeout,
                socket_timeout=socket_timeout,
                socket_keepalive=True,
                socket_keepalive_options={
                    socket.TCP_KEEPIDLE: 1,  # TCP_KEEPIDLE
                    socket.TCP_KEEPINTVL: 1,  # TCP_KEEPINTVL
                    socket.TCP_KEEPCNT: 5,  # TCP_KEEPCNT
                },
                health_check_interval=health_check_interval,
                max_connections=max_connections
            )

            # 测试连接
            await self._client.ping()
            self._connected = True
            logger.info(f"Redis 缓存连接成功: {redis_url}, max_connections={max_connections}")
            return True

        except (redis.ConnectionError, redis.TimeoutError) as e:
            logger.warning(f"Redis 连接失败，将降级到直接 API 调用: {e}")
            self._connected = False
            self._client = None
            return False
        except Exception as e:
            logger.error(f"Redis 连接时发生未预期错误: {e}")
            self._connected = False
            self._client = None
            return False
    
    async def close(self):
        """关闭 Redis 连接"""
        if self._client:
            try:
                await self._client.aclose()
                logger.info("Redis 连接已关闭")
            except Exception as e:
                logger.warning(f"关闭 Redis 连接时出错: {e}")
            finally:
                self._client = None
                self._connected = False
    
    async def get(self, key: str) -> Optional[str]:
        """
        获取缓存值
        
        Args:
            key: 缓存键
        
        Returns:
            Optional[str]: 缓存值，不存在或出错返回 None
        """
        if not self._connected or not self._client:
            return None
        
        try:
            value = await self._client.get(key)
            return value
        except redis.RedisError as e:
            logger.warning(f"Redis 读取失败 (key={key}): {e}")
            return None
        except Exception as e:
            logger.error(f"Redis 读取时发生未预期错误 (key={key}): {e}")
            return None
    
    async def set(
        self,
        key: str,
        value: str,
        expire: int
    ) -> bool:
        """
        设置缓存值
        
        Args:
            key: 缓存键
            value: 缓存值
            expire: 过期时间（秒）
        
        Returns:
            bool: 是否设置成功
        """
        if not self._connected or not self._client:
            return False
        
        try:
            await self._client.set(key, value, ex=expire)
            return True
        except redis.RedisError as e:
            logger.error(f"Redis 写入失败 (key={key}): {e}")
            return False
        except Exception as e:
            logger.error(f"Redis 写入时发生未预期错误 (key={key}): {e}")
            return False
    
    async def delete(self, key: str) -> bool:
        """
        删除缓存键
        
        Args:
            key: 缓存键
        
        Returns:
            bool: 是否删除成功
        """
        if not self._connected or not self._client:
            return False
        
        try:
            await self._client.delete(key)
            return True
        except redis.RedisError as e:
            logger.error(f"Redis 删除失败 (key={key}): {e}")
            return False
        except Exception as e:
            logger.error(f"Redis 删除时发生未预期错误 (key={key}): {e}")
            return False
    
    async def delete_pattern(self, pattern: str) -> int:
        """
        按模式删除缓存键
        
        Args:
            pattern: 键模式（支持 * 通配符）
        
        Returns:
            int: 删除的键数量
        """
        if not self._connected or not self._client:
            return 0
        
        try:
            keys = []
            async for key in self._client.scan_iter(match=pattern):
                keys.append(key)
            
            if keys:
                deleted = await self._client.delete(*keys)
                logger.info(f"按模式删除缓存: pattern={pattern}, deleted={deleted}")
                return deleted
            return 0
        except redis.RedisError as e:
            logger.error(f"Redis 按模式删除失败 (pattern={pattern}): {e}")
            return 0
        except Exception as e:
            logger.error(f"Redis 按模式删除时发生未预期错误 (pattern={pattern}): {e}")
            return 0
    
    @property
    def is_connected(self) -> bool:
        """检查 Redis 是否已连接"""
        return self._connected

    async def acquire_lock(self, key: str, ttl_seconds: int = 30) -> bool:
        """
        获取分布式锁（防重复提交）
        使用 SET NX EX 语义；Redis 不可用时返回 False（不加锁）
        """
        if not self._connected or not self._client:
            return False
        try:
            # setnx with expire
            result = await self._client.set(key, "1", ex=ttl_seconds, nx=True)
            return bool(result)
        except Exception as e:
            logger.warning(f"获取锁失败 (key={key}): {e}")
            return False

    async def release_lock(self, key: str) -> bool:
        """
        释放分布式锁
        """
        return await self.delete(key)


# 全局 Redis 客户端实例 todo 有没有性能问题或其他
redis_client = RedisClient()
