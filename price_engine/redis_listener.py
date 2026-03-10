"""
Redis Pub/Sub Listener Module

监听 Redis Pub/Sub 通道，接收配置更新和订阅请求通知。

功能：
- 订阅 Redis 频道：price_targets_update、subscription_request:*、subscription_cancel:*
- 处理 price_targets_update：重新加载价格目标
- 处理 subscription_request：创建币安订阅
- 处理 subscription_cancel：启动取消订阅倒计时

需求：4.1-4.9
"""

import asyncio
import logging
from datetime import datetime, timezone
from typing import Callable, Awaitable, Optional, Dict, Any
import msgspec

import redis.asyncio as redis
from redis.asyncio.client import PubSub

from config import settings

logger = logging.getLogger("PriceEngine.RedisListener")
logger.info("RedisListener JSON backend selected: msgspec")


def _json_loads(payload: str | bytes):
    return msgspec.json.decode(payload)


# Redis 频道名称常量
CHANNEL_PRICE_TARGETS_UPDATE = "price_targets_update"
CHANNEL_SUBSCRIPTION_REQUEST_PREFIX = "subscription_request:"
CHANNEL_SUBSCRIPTION_CANCEL_PREFIX = "subscription_cancel:"


class RedisListener:
    """
    Redis Pub/Sub 监听器类
    
    监听 Redis 频道，处理配置更新和订阅请求。
    
    需求：4.1-4.9
    """
    
    def __init__(
        self,
        redis_url: str = None,
        on_price_targets_update: Optional[Callable[[str, str], Awaitable[None]]] = None,
        on_subscription_request: Optional[Callable[[str], Awaitable[None]]] = None,
        on_subscription_cancel: Optional[Callable[[str], Awaitable[None]]] = None
    ):
        """
        初始化 Redis 监听器。
        
        Args:
            redis_url: Redis 连接 URL（默认从配置读取）
            on_price_targets_update: 价格目标更新回调，参数为 (symbol, action)
            on_subscription_request: 订阅请求回调，参数为 symbol
            on_subscription_cancel: 取消订阅回调，参数为 symbol
        
        需求：4.1 - 订阅 Redis 频道
        """
        self._redis_url = redis_url or settings.REDIS_URL
        self._redis_client: Optional[redis.Redis] = None
        self._pubsub: Optional[PubSub] = None
        
        # 回调函数
        self._on_price_targets_update = on_price_targets_update
        self._on_subscription_request = on_subscription_request
        self._on_subscription_cancel = on_subscription_cancel
        
        # 运行状态
        self._running: bool = False
        self._listen_task: Optional[asyncio.Task] = None
        self._reconnect_task: Optional[asyncio.Task] = None
        
        # 重连配置
        self._retry_count: int = 0
        self._max_retries: int = 10
        self._base_reconnect_delay: int = 1
        self._max_reconnect_delay: int = 30
        
        logger.info(f"RedisListener initialized with URL: {self._redis_url}")
    
    def set_on_price_targets_update(
        self, 
        callback: Callable[[str, str], Awaitable[None]]
    ) -> None:
        """设置价格目标更新回调函数。"""
        self._on_price_targets_update = callback
    
    def set_on_subscription_request(
        self, 
        callback: Callable[[str], Awaitable[None]]
    ) -> None:
        """设置订阅请求回调函数。"""
        self._on_subscription_request = callback
    
    def set_on_subscription_cancel(
        self, 
        callback: Callable[[str], Awaitable[None]]
    ) -> None:
        """设置取消订阅回调函数。"""
        self._on_subscription_cancel = callback
    
    async def connect(self) -> None:
        """
        连接到 Redis 并订阅频道。
        
        需求：4.1 - 订阅 Redis 频道 price_targets_update、subscription_request:*、subscription_cancel:*
        """
        try:
            logger.info("Connecting to Redis...")
            
            # 创建 Redis 客户端
            self._redis_client = redis.from_url(
                self._redis_url,
                encoding="utf-8",
                decode_responses=True,
                socket_connect_timeout=settings.REDIS_CONNECTION_TIMEOUT,
                socket_timeout=settings.REDIS_OPERATION_TIMEOUT,
                max_connections=settings.REDIS_MAX_CONNECTIONS,
                health_check_interval=settings.REDIS_HEALTH_CHECK_INTERVAL,
                retry_on_timeout=settings.REDIS_RETRY_ON_TIMEOUT,
            )
            
            # 测试连接
            await self._redis_client.ping()
            logger.info("Successfully connected to Redis")
            
            # 创建 PubSub 对象
            self._pubsub = self._redis_client.pubsub()
            
            # 订阅频道
            # 需求：4.1 - 订阅 price_targets_update 频道
            await self._pubsub.subscribe(CHANNEL_PRICE_TARGETS_UPDATE)
            logger.info(f"Subscribed to channel: {CHANNEL_PRICE_TARGETS_UPDATE}")
            
            # 使用模式订阅 subscription_request:* 和 subscription_cancel:*
            await self._pubsub.psubscribe(
                f"{CHANNEL_SUBSCRIPTION_REQUEST_PREFIX}*",
                f"{CHANNEL_SUBSCRIPTION_CANCEL_PREFIX}*"
            )
            logger.info(
                f"Subscribed to patterns: {CHANNEL_SUBSCRIPTION_REQUEST_PREFIX}*, "
                f"{CHANNEL_SUBSCRIPTION_CANCEL_PREFIX}*"
            )
            
            self._retry_count = 0
            
        except Exception as e:
            logger.error(f"Failed to connect to Redis: {e}")
            raise
    
    async def disconnect(self) -> None:
        """
        断开 Redis 连接。
        
        需求：1.5 - 优雅地关闭所有连接
        """
        self._running = False
        
        # 取消监听任务
        if self._listen_task:
            self._listen_task.cancel()
            try:
                await self._listen_task
            except asyncio.CancelledError:
                pass
            self._listen_task = None
        
        # 取消重连任务
        if self._reconnect_task:
            self._reconnect_task.cancel()
            try:
                await self._reconnect_task
            except asyncio.CancelledError:
                pass
            self._reconnect_task = None
        
        # 取消订阅并关闭 PubSub
        if self._pubsub:
            try:
                await self._pubsub.unsubscribe()
                await self._pubsub.punsubscribe()
                await self._pubsub.aclose()
            except Exception as e:
                logger.warning(f"Error closing PubSub: {e}")
            self._pubsub = None
        
        # 关闭 Redis 客户端
        if self._redis_client:
            try:
                await self._redis_client.aclose()
            except Exception as e:
                logger.warning(f"Error closing Redis client: {e}")
            self._redis_client = None
        
        logger.info("Disconnected from Redis")
    
    async def start(self) -> None:
        """
        启动监听循环。
        
        需求：4.1 - 订阅 Redis 频道并开始监听
        """
        if self._running:
            logger.warning("RedisListener already running")
            return
        
        if not self._pubsub:
            await self.connect()
        
        self._running = True
        self._listen_task = asyncio.create_task(self._listen_loop())
        logger.info("RedisListener started")
    
    async def stop(self) -> None:
        """停止监听循环。"""
        await self.disconnect()
        logger.info("RedisListener stopped")
    
    async def _listen_loop(self) -> None:
        """
        消息监听循环。
        
        需求：4.8 - Pub/Sub 连接断开时自动重新订阅
        """
        while self._running:
            try:
                # 使用 get_message 而不是 listen() 以便更好地控制
                message = await self._pubsub.get_message(
                    ignore_subscribe_messages=True,
                    timeout=1.0
                )
                
                if message:
                    await self._handle_message(message)
                    
            except redis.ConnectionError as e:
                logger.error(f"Redis connection lost: {e}")
                if self._running:
                    await self._handle_disconnect()
                break
                
            except asyncio.CancelledError:
                logger.info("Listen loop cancelled")
                break
                
            except Exception as e:
                logger.error(f"Error in listen loop: {e}")
                # 短暂等待后继续
                await asyncio.sleep(0.1)
    
    async def _handle_message(self, message: Dict[str, Any]) -> None:
        """
        处理接收到的 Pub/Sub 消息。
        
        Args:
            message: Redis Pub/Sub 消息字典
        
        需求：4.2-4.6
        """
        try:
            msg_type = message.get("type")
            channel = message.get("channel") or message.get("pattern")
            data = message.get("data")
            
            logger.debug(f"Received message: type={msg_type}, channel={channel}")
            
            # 处理普通订阅消息
            if msg_type == "message":
                if channel == CHANNEL_PRICE_TARGETS_UPDATE:
                    await self._handle_price_targets_update(data)
            
            # 处理模式订阅消息
            elif msg_type == "pmessage":
                actual_channel = message.get("channel", "")
                
                if actual_channel.startswith(CHANNEL_SUBSCRIPTION_REQUEST_PREFIX):
                    symbol = actual_channel[len(CHANNEL_SUBSCRIPTION_REQUEST_PREFIX):]
                    await self._handle_subscription_request(symbol, data)
                    
                elif actual_channel.startswith(CHANNEL_SUBSCRIPTION_CANCEL_PREFIX):
                    symbol = actual_channel[len(CHANNEL_SUBSCRIPTION_CANCEL_PREFIX):]
                    await self._handle_subscription_cancel(symbol, data)
                    
        except Exception as e:
            logger.error(f"Error handling message: {e}")
    
    async def _handle_price_targets_update(self, data: str) -> None:
        """
        处理价格目标更新消息。
        
        Args:
            data: JSON 格式的消息数据
        
        需求：4.2 - 解析 JSON 消息获取 symbol 和 action
        需求：4.3 - action 为 "create" 或 "update" 时重新加载指定交易对的活跃价格目标
        需求：4.4 - action 为 "delete" 时从内存中移除指定交易对的对应价格目标
        需求：4.7 - 原子性地替换旧缓存为新数据
        需求：4.9 - 重新加载失败时保留现有缓存并记录错误
        """
        try:
            # 需求：4.2 - 解析 JSON 消息
            message = _json_loads(data)
            symbol = message.get("symbol")
            action = message.get("action")
            
            if not symbol or not action:
                logger.warning(f"Invalid price_targets_update message: {data}")
                return
            
            logger.info(
                f"Received price_targets_update: symbol={symbol}, action={action}"
            )
            
            # 调用回调函数
            if self._on_price_targets_update:
                try:
                    await self._on_price_targets_update(symbol, action)
                except Exception as e:
                    # 需求：4.9 - 重新加载失败时保留现有缓存并记录错误
                    logger.error(
                        f"Error in price_targets_update callback for {symbol}: {e}"
                    )
            else:
                logger.warning("No callback set for price_targets_update")
                
        except msgspec.DecodeError as e:
            logger.error(f"Failed to parse price_targets_update message (backend=msgspec): {e}")
        except Exception as e:
            logger.error(f"Error handling price_targets_update: {e}")
    
    async def _handle_subscription_request(self, symbol: str, data: str) -> None:
        """
        处理订阅请求消息。
        
        Args:
            symbol: 交易对符号（从频道名称提取）
            data: 消息数据（可能为空或包含额外信息）
        
        需求：4.5 - 检查是否已存在订阅，如不存在则创建币安 WebSocket 订阅
        """
        try:
            logger.info(f"Received subscription_request for {symbol}")
            
            # 调用回调函数
            if self._on_subscription_request:
                try:
                    await self._on_subscription_request(symbol)
                except Exception as e:
                    logger.error(
                        f"Error in subscription_request callback for {symbol}: {e}"
                    )
            else:
                logger.warning("No callback set for subscription_request")
                
        except Exception as e:
            logger.error(f"Error handling subscription_request for {symbol}: {e}")
    
    async def _handle_subscription_cancel(self, symbol: str, data: str) -> None:
        """
        处理取消订阅请求消息。
        
        Args:
            symbol: 交易对符号（从频道名称提取）
            data: 消息数据（可能为空或包含额外信息）
        
        需求：4.6 - 检查订阅数，调用优先队列查询函数检查该交易对是否存在价格目标，
                   符合条件则启动 60 秒倒计时
        """
        try:
            logger.info(f"Received subscription_cancel for {symbol}")
            
            # 调用回调函数
            if self._on_subscription_cancel:
                try:
                    await self._on_subscription_cancel(symbol)
                except Exception as e:
                    logger.error(
                        f"Error in subscription_cancel callback for {symbol}: {e}"
                    )
            else:
                logger.warning("No callback set for subscription_cancel")
                
        except Exception as e:
            logger.error(f"Error handling subscription_cancel for {symbol}: {e}")
    
    async def _handle_disconnect(self) -> None:
        """
        处理 Redis 连接断开，启动重连。
        
        需求：4.8 - Pub/Sub 连接断开时自动重新订阅
        """
        if not self._running:
            return
        
        logger.info("Starting Redis reconnection process...")
        self._reconnect_task = asyncio.create_task(self._reconnect())
    
    async def _reconnect(self) -> None:
        """
        重连逻辑，使用指数退避。
        
        需求：4.8 - Pub/Sub 连接断开时自动重新订阅
        """
        while self._running and self._retry_count < self._max_retries:
            # 计算退避延迟
            delay = min(
                self._base_reconnect_delay * (2 ** self._retry_count),
                self._max_reconnect_delay
            )
            
            logger.info(
                f"Reconnecting to Redis in {delay} seconds... "
                f"(attempt {self._retry_count + 1}/{self._max_retries})"
            )
            
            await asyncio.sleep(delay)
            
            if not self._running:
                break
            
            try:
                # 清理旧连接
                if self._pubsub:
                    try:
                        await self._pubsub.aclose()
                    except Exception:
                        pass
                    self._pubsub = None
                
                if self._redis_client:
                    try:
                        await self._redis_client.aclose()
                    except Exception:
                        pass
                    self._redis_client = None
                
                # 重新连接
                await self.connect()
                
                # 重新启动监听循环
                self._listen_task = asyncio.create_task(self._listen_loop())
                
                logger.info("Successfully reconnected to Redis")
                return
                
            except Exception as e:
                logger.error(f"Redis reconnection attempt {self._retry_count + 1} failed: {e}")
                self._retry_count += 1
        
        # 达到最大重试次数
        if self._retry_count >= self._max_retries:
            logger.critical(
                f"Failed to reconnect to Redis after {self._max_retries} attempts. "
                "Manual intervention required!"
            )
    
    @property
    def is_connected(self) -> bool:
        """检查是否已连接到 Redis。"""
        return self._redis_client is not None and self._pubsub is not None
    
    @property
    def is_running(self) -> bool:
        """检查监听器是否正在运行。"""
        return self._running
    
    def get_stats(self) -> Dict[str, Any]:
        """
        获取监听器统计信息。
        
        Returns:
            统计信息字典
        """
        return {
            "connected": self.is_connected,
            "running": self.is_running,
            "retry_count": self._retry_count,
            "redis_url": self._redis_url
        }


# 全局 Redis 监听器实例
redis_listener = RedisListener()


# 便捷函数
async def start_redis_listener() -> None:
    """启动 Redis 监听器。"""
    await redis_listener.start()


async def stop_redis_listener() -> None:
    """停止 Redis 监听器。"""
    await redis_listener.stop()
