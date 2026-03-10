import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, Optional, Callable, Awaitable, Set

from config import settings

logger = logging.getLogger("PriceEngine.SubscriptionManager")


@dataclass
class SubscriptionState:
    """
    订阅状态数据类
    
    记录每个交易对的订阅状态和倒计时任务。
    
    需求：24.9 - 在内存中记录每个交易对的订阅状态和倒计时任务
    """
    # 是否已订阅数据源
    subscribed: bool = False
    # 倒计时任务
    countdown_task: Optional[asyncio.Task] = field(default=None, repr=False)
    # 订阅时间
    subscribed_at: Optional[datetime] = None
    # 倒计时开始时间
    countdown_started_at: Optional[datetime] = None


class SubscriptionManager:
    """
    订阅管理器类
    
    管理币安 WebSocket 订阅状态，实现按需动态订阅管理。
    
    需求：24.1-24.10
    """
    
    def __init__(
        self,
        subscribe_callback: Optional[Callable[[str], Awaitable[bool]]] = None,
        unsubscribe_callback: Optional[Callable[[str], Awaitable[bool]]] = None,
        has_future_targets_callback: Optional[Callable[[str], bool]] = None,
        countdown_seconds: int = None
    ):
        """
        初始化订阅管理器。
        
        Args:
            subscribe_callback: 订阅回调函数，接收平台符号，返回是否成功
            unsubscribe_callback: 取消订阅回调函数，接收平台符号，返回是否成功
            has_future_targets_callback: 检查是否存在未来目标的回调函数
            countdown_seconds: 取消订阅倒计时秒数（默认从配置读取）
        
        需求：24.1 - 价格引擎启动时不预先订阅任何交易对
        """
        self._subscriptions: Dict[str, SubscriptionState] = {}
        self._subscribe_callback = subscribe_callback
        self._unsubscribe_callback = unsubscribe_callback
        self._has_future_targets_callback = has_future_targets_callback
        self._countdown_seconds = countdown_seconds or settings.UNSUBSCRIBE_COUNTDOWN
        self._lock = asyncio.Lock()
        
        logger.info(
            f"SubscriptionManager initialized with "
            f"countdown_seconds={self._countdown_seconds}"
        )
    
    def set_subscribe_callback(
        self, 
        callback: Callable[[str], Awaitable[bool]]
    ) -> None:
        """设置订阅回调函数。"""
        self._subscribe_callback = callback
    
    def set_unsubscribe_callback(
        self, 
        callback: Callable[[str], Awaitable[bool]]
    ) -> None:
        """设置取消订阅回调函数。"""
        self._unsubscribe_callback = callback
    
    def set_has_future_targets_callback(
        self, 
        callback: Callable[[str], bool]
    ) -> None:
        """设置检查未来目标的回调函数。"""
        self._has_future_targets_callback = callback
    
    async def handle_subscribe_request(self, symbol: str) -> bool:
        """
        处理订阅请求。
        
        检查该交易对是否已订阅，如未订阅则动态添加订阅。
        如果存在倒计时任务，则取消倒计时。
        
        Args:
            symbol: 平台符号（如 BTC/TAKER、BTCUSDT、XAUUSD、EURUSDT）
        
        Returns:
            订阅是否成功
        
        需求：24.2 - 同一交易对被多个前端客户端请求时仅维护一个币安订阅
        需求：24.3 - 检查该交易对是否已订阅，如未订阅则动态添加订阅
        需求：24.7 - 60 秒倒计时期间接收到新订阅请求时取消倒计时并保持订阅
        需求：24.10 - 订阅或取消订阅时记录日志
        """
        async with self._lock:
            logger.info(f"Handling subscribe request for {symbol}")
            
            # 获取或创建订阅状态
            if symbol not in self._subscriptions:
                self._subscriptions[symbol] = SubscriptionState()
            
            state = self._subscriptions[symbol]
            
            # 需求：24.7 - 如果存在倒计时任务，取消它
            if state.countdown_task is not None:
                self._cancel_countdown(symbol)
                logger.info(
                    f"Cancelled countdown for {symbol} due to new subscribe request"
                )
            
            # 需求：24.3 - 检查是否已订阅
            if state.subscribed:
                logger.debug(f"Already subscribed to {symbol}, reusing existing subscription")
                return True
            
            # 调用订阅回调
            if self._subscribe_callback is None:
                logger.error("Subscribe callback not set")
                return False
            
            try:
                success = await self._subscribe_callback(symbol)
                
                if success:
                    state.subscribed = True
                    state.subscribed_at = datetime.now(timezone.utc)
                    logger.info(f"Successfully subscribed to {symbol}")
                else:
                    logger.error(f"Failed to subscribe to {symbol}")
                
                return success
                
            except Exception as e:
                logger.error(f"Error subscribing to {symbol}: {e}")
                return False
    
    async def handle_unsubscribe_request(self, symbol: str) -> bool:
        """
        处理取消订阅请求。
        
        检查该交易对的优先队列中是否存在未来的价格目标：
        - 如果存在未来目标，保持订阅不启动倒计时
        - 如果不存在未来目标，启动 60 秒倒计时
        
        Args:
            symbol: 平台符号（如 BTC/TAKER）
        
        Returns:
            处理是否成功
        
        需求：24.4 - 检查该交易对的优先队列中是否存在未来的价格目标
        需求：24.5 - 订阅数从 1 变为 0 且该交易对优先队列为空时启动 60 秒倒计时
        需求：24.6 - 订阅数从 1 变为 0 但该交易对优先队列中仍有未来目标时保持币安订阅
        需求：24.10 - 订阅或取消订阅时记录日志
        """
        async with self._lock:
            logger.info(f"Handling unsubscribe request for {symbol}")
            
            # 检查是否存在订阅状态
            if symbol not in self._subscriptions:
                logger.debug(f"No subscription state for {symbol}")
                return True
            
            state = self._subscriptions[symbol]
            
            # 检查是否已订阅
            if not state.subscribed:
                logger.debug(f"Not subscribed to {symbol}")
                return True
            
            # 如果已经有倒计时任务在运行，不需要再启动
            if state.countdown_task is not None and not state.countdown_task.done():
                logger.debug(f"Countdown already running for {symbol}")
                return True
            
            # 需求：24.4, 24.6 - 检查优先队列是否存在未来目标
            has_future_targets = False
            if self._has_future_targets_callback is not None:
                try:
                    has_future_targets = self._has_future_targets_callback(symbol)
                except Exception as e:
                    logger.error(f"Error checking future targets for {symbol}: {e}")
            
            if has_future_targets:
                # 需求：24.6 - 存在未来目标，保持订阅
                logger.info(
                    f"Keeping subscription for {symbol} due to future price targets"
                )
                return True
            
            # 需求：24.5 - 启动 60 秒倒计时
            await self._start_countdown(symbol)
            logger.info(
                f"Started {self._countdown_seconds}s countdown for {symbol}"
            )
            
            return True
    
    async def _start_countdown(self, symbol: str) -> None:
        """
        启动取消订阅倒计时。
        
        倒计时结束后，如果订阅数仍为 0，则发送 UNSUBSCRIBE 消息。
        
        Args:
            symbol: 平台符号（如 BTC/TAKER）
        
        需求：24.5 - 启动 60 秒倒计时
        需求：24.8 - 60 秒倒计时结束且订阅数仍为 0 时发送 UNSUBSCRIBE 消息
        """
        if symbol not in self._subscriptions:
            return
        
        state = self._subscriptions[symbol]
        
        # 取消现有的倒计时任务
        if state.countdown_task is not None and not state.countdown_task.done():
            state.countdown_task.cancel()
            try:
                await state.countdown_task
            except asyncio.CancelledError:
                pass
        
        # 创建新的倒计时任务
        async def countdown_task():
            try:
                state.countdown_started_at = datetime.now(timezone.utc)
                logger.debug(
                    f"Countdown started for {symbol}, "
                    f"will unsubscribe in {self._countdown_seconds}s"
                )
                
                await asyncio.sleep(self._countdown_seconds)
                
                # 倒计时结束，执行取消订阅
                # 需求：24.8 - 发送 UNSUBSCRIBE 消息
                await self._execute_unsubscribe(symbol)
                
            except asyncio.CancelledError:
                logger.debug(f"Countdown cancelled for {symbol}")
                raise
            except Exception as e:
                logger.error(f"Error in countdown task for {symbol}: {e}")
        
        state.countdown_task = asyncio.create_task(countdown_task())
    
    def _cancel_countdown(self, symbol: str) -> None:
        """
        取消倒计时。
        
        Args:
            symbol: 平台符号（如 BTC/TAKER）
        
        需求：24.7 - 取消倒计时并保持订阅
        """
        if symbol not in self._subscriptions:
            return
        
        state = self._subscriptions[symbol]
        
        if state.countdown_task is not None and not state.countdown_task.done():
            state.countdown_task.cancel()
            logger.debug(f"Countdown task cancelled for {symbol}")
        
        state.countdown_task = None
        state.countdown_started_at = None
    
    async def _execute_unsubscribe(self, symbol: str) -> None:
        """
        执行取消订阅操作。
        
        Args:
            symbol: 平台符号（如 BTC/TAKER）
        """
        # 需要重新获取锁，因为这是在异步任务中执行的
        async with self._lock:
            if symbol not in self._subscriptions:
                return
            
            state = self._subscriptions[symbol]
            
            # 再次检查是否仍然需要取消订阅
            # （可能在倒计时期间收到了新的订阅请求）
            if state.countdown_task is None:
                logger.debug(
                    f"Skipping unsubscribe for {symbol}: countdown was cancelled"
                )
                return
            
            if self._unsubscribe_callback is None:
                logger.error("Unsubscribe callback not set")
                return
            
            try:
                success = await self._unsubscribe_callback(symbol)
                
                if success:
                    state.subscribed = False
                    state.subscribed_at = None
                    state.countdown_task = None
                    state.countdown_started_at = None
                    logger.info(f"Successfully unsubscribed from {symbol}")
                else:
                    logger.error(f"Failed to unsubscribe from {symbol}")
                    
            except Exception as e:
                logger.error(f"Error unsubscribing from {symbol}: {e}")
    
    def is_subscribed(self, symbol: str) -> bool:
        """
        检查是否已订阅指定交易对。
        
        Args:
            symbol: 平台符号（如 BTC/TAKER）
        
        Returns:
            是否已订阅
        """
        if symbol not in self._subscriptions:
            return False
        return self._subscriptions[symbol].subscribed
    
    def is_countdown_active(self, symbol: str) -> bool:
        """
        检查是否有活跃的倒计时任务。
        
        Args:
            symbol: 平台符号（如 BTC/TAKER）
        
        Returns:
            是否有活跃的倒计时
        """
        if symbol not in self._subscriptions:
            return False
        
        state = self._subscriptions[symbol]
        return (
            state.countdown_task is not None and 
            not state.countdown_task.done()
        )
    
    def get_subscribed_symbols(self) -> Set[str]:
        """
        获取所有已订阅的交易对符号。
        
        Returns:
            已订阅的交易对符号集合
        """
        return {
            symbol for symbol, state in self._subscriptions.items()
            if state.subscribed
        }
    
    def get_subscription_state(self, symbol: str) -> Optional[SubscriptionState]:
        """
        获取指定交易对的订阅状态。
        
        Args:
            symbol: 平台符号（如 BTC/TAKER）
        
        Returns:
            订阅状态，如果不存在返回 None
        """
        return self._subscriptions.get(symbol)
    
    async def cleanup(self) -> None:
        """
        清理所有订阅和倒计时任务。
        
        在关闭时调用，确保所有资源被正确释放。
        """
        async with self._lock:
            for symbol, state in self._subscriptions.items():
                # 取消倒计时任务
                if state.countdown_task is not None and not state.countdown_task.done():
                    state.countdown_task.cancel()
                    try:
                        await state.countdown_task
                    except asyncio.CancelledError:
                        pass
                
                # 取消订阅
                if state.subscribed and self._unsubscribe_callback is not None:
                    try:
                        await self._unsubscribe_callback(symbol)
                    except Exception as e:
                        logger.error(f"Error unsubscribing from {symbol} during cleanup: {e}")
            
            self._subscriptions.clear()
            logger.info("SubscriptionManager cleanup completed")
    
    def get_stats(self) -> Dict:
        """
        获取订阅管理器统计信息。
        
        Returns:
            统计信息字典
        """
        subscribed_count = sum(
            1 for state in self._subscriptions.values() 
            if state.subscribed
        )
        countdown_count = sum(
            1 for state in self._subscriptions.values()
            if state.countdown_task is not None and not state.countdown_task.done()
        )
        
        return {
            "total_symbols": len(self._subscriptions),
            "subscribed_count": subscribed_count,
            "countdown_count": countdown_count,
            "subscribed_symbols": list(self.get_subscribed_symbols())
        }