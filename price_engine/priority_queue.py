"""
Priority Queue Manager Module

管理每个交易对的价格目标优先队列，用于快速查找下一个价格目标。

功能：
- 从 PostgreSQL 加载活跃价格目标到内存优先队列
- 获取下一个有效目标（自动清理过期）
- 检查是否存在未来目标
- 更新指定交易对的目标队列
- 定期清理过期目标

需求：3.1-3.6, 26.1-26.6
"""

import asyncio
import heapq
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from typing import Dict, List, Optional, Union, Tuple

from config import settings

logger = logging.getLogger("PriceEngine.PriorityQueue")


@dataclass(order=True)
class PriceTarget:
    """
    价格目标数据类
    
    用于优先队列排序，按 target_time 升序排列。
    """
    target_time: datetime
    target_price: Decimal = field(compare=False)
    symbol: str = field(compare=False)
    id: int = field(compare=False, default=0)
    is_active: bool = field(compare=False, default=True)
    created_time: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    _ts_distance: Optional[float] = None

    def ts_distance(self):
        """总秒数路程"""
        if self._ts_distance is None:
            self._ts_distance = (self.target_time - self.created_time).total_seconds()
        return self._ts_distance

    def __post_init__(self):
        """确保 target_time 是时区感知的。"""
        if self.target_time.tzinfo is None:
            self.target_time = self.target_time.replace(tzinfo=timezone.utc)


class PriorityQueueManager:
    """
    优先队列管理器类
    
    为每个交易对维护一个按 target_time 排序的优先队列，
    用于快速查找下一个价格目标。
    
    需求：3.1-3.6, 26.1-26.6
    """

    def __init__(self):
        """初始化优先队列管理器。"""
        # 优先队列字典：{symbol: [PriceTarget, ...]}
        self._queues: Dict[str, List[PriceTarget]] = {}
        # 队列锁，防止并发修改
        self._lock: asyncio.Lock = asyncio.Lock()
        # 清理任务
        self._cleanup_task: Optional[asyncio.Task] = None
        # 清理间隔（秒）
        self._cleanup_interval: int = settings.CLEANUP_INTERVAL
        # 数据库会话工厂（延迟设置）
        self._session_factory = None

    def set_session_factory(self, session_factory) -> None:
        """
        设置数据库会话工厂。
        
        Args:
            session_factory: 异步会话工厂函数
        """
        self._session_factory = session_factory

    async def load_from_db(self, symbol: Optional[str] = None) -> None:
        """
        从 PostgreSQL 加载活跃价格目标到内存优先队列。
        
        查询所有活跃的价格目标（is_active=true 且 target_time >= 当前时间），
        为每个交易对创建按 target_time 升序排序的优先队列。
        
        Args:
            symbol: 可选，指定交易对符号。如果为 None，加载所有交易对。
        
        需求：3.1-3.5
        """
        if self._session_factory is None:
            logger.error("Session factory not set. Cannot load from database.")
            return

        async with self._lock:
            try:
                from sqlalchemy import select

                async with self._session_factory() as session:
                    current_time = datetime.now(timezone.utc)

                    # 动态导入模型，避免循环依赖
                    # 注意：在 price_engine 中需要单独定义或导入模型
                    from models import PriceTargetModel

                    # 构建查询
                    query = select(PriceTargetModel).where(
                        PriceTargetModel.is_active == True,
                        PriceTargetModel.target_time >= current_time
                    )

                    if symbol:
                        query = query.where(PriceTargetModel.symbol == symbol)

                    query = query.order_by(PriceTargetModel.target_time.asc())

                    result = await session.execute(query)
                    db_targets = result.scalars().all()

                    # 如果指定了 symbol，只更新该交易对的队列
                    if symbol:
                        self._queues[symbol] = []
                    else:
                        # 清空所有队列
                        self._queues.clear()

                    # 将数据库记录转换为 PriceTarget 并添加到队列
                    for db_target in db_targets:
                        target = PriceTarget(
                            id=db_target.id,
                            symbol=db_target.symbol,
                            target_time=db_target.target_time,
                            target_price=db_target.target_price,
                            is_active=db_target.is_active,
                            created_time=db_target.updated_at
                        )

                        if target.symbol not in self._queues:
                            self._queues[target.symbol] = []

                        heapq.heappush(self._queues[target.symbol], target)

                    loaded_count = sum(len(q) for q in self._queues.values())
                    symbols_count = len(self._queues)

                    if symbol:
                        logger.info(
                            f"Loaded {len(self._queues.get(symbol, []))} "
                            f"price targets for {symbol}"
                        )
                    else:
                        logger.info(
                            f"Loaded {loaded_count} price targets "
                            f"for {symbols_count} symbols"
                        )

            except ImportError as e:
                logger.error(f"Failed to import model: {e}")
                # 使用空队列继续运行
                if symbol:
                    self._queues[symbol] = []
            except Exception as e:
                logger.error(f"Failed to load price targets from database: {e}")
                # 保留现有缓存并记录错误
                # 需求：3.5 - 加载失败时记录错误并继续使用空优先队列

    def load_targets(self, targets: List[PriceTarget], symbol: Optional[str] = None) -> None:
        """
        直接加载价格目标列表到内存（用于测试或手动加载）。
        
        Args:
            targets: 价格目标列表
            symbol: 可选，指定交易对符号。如果为 None，从 targets 中提取。
        """
        if symbol:
            # 只更新指定交易对
            self._queues[symbol] = []
            for target in targets:
                if target.symbol == symbol:
                    heapq.heappush(self._queues[symbol], target)
        else:
            # 清空并重新加载所有
            self._queues.clear()
            for target in targets:
                if target.symbol not in self._queues:
                    self._queues[target.symbol] = []
                heapq.heappush(self._queues[target.symbol], target)

    def get_next_target(self, symbol: str, current_dt: datetime | None = None, return_last_expired: bool = False) -> \
            Union[Optional[PriceTarget], Tuple[Optional[PriceTarget], Optional[PriceTarget]]]:
        """
        获取下一个有效目标（自动清理过期）。
        
        从优先队列中查找下一个价格目标（target_time >= 当前时间的第一个目标），
        自动移除所有过期目标。
        
        Args:
            symbol: 交易对符号（平台符号，如 BTC/TAKER）
        
        Returns:
            下一个有效的价格目标，如果不存在返回 None
        
        需求：26.1-26.5
        :param symbol: 市场符号
        :param current_dt: 当前时间
        :param return_last_expired: 是否返回最后一个过期目标
        """
        if symbol not in self._queues:
            return None if not return_last_expired else (None, None)

        queue = self._queues[symbol]
        current_time = datetime.now(timezone.utc) if current_dt is None else current_dt

        # 自动清理过期目标
        # 需求：26.2 - 自动移除优先队列中所有 target_time < 当前时间的过期目标
        expired = None
        while queue and queue[0].target_time < current_time:
            expired = heapq.heappop(queue)
            logger.debug(
                f"Removed expired target for {symbol}: "
                f"target_time={expired.target_time}, "
                f"target_price={expired.target_price}"
            )

        # 需求：26.3, 26.4 - 返回队列中第一个有效目标，或 None
        if queue:
            return (queue[0], expired) if return_last_expired else queue[0]

        return (None, expired) if return_last_expired else None

    def has_future_targets(self, symbol: str) -> bool:
        """
        检查是否存在未来目标。
        
        先清理过期目标，再判断队列是否为空。
        
        Args:
            symbol: 交易对符号（平台符号，如 BTC/TAKER）
        
        Returns:
            如果存在未来目标返回 True，否则返回 False
        
        需求：26.6
        """
        # 调用 get_next_target 会自动清理过期目标
        return self.get_next_target(symbol) is not None

    def update_target(self, symbol: str, targets: List[PriceTarget]) -> None:
        """
        更新指定交易对的目标队列。
        
        原子性地替换旧缓存为新数据。
        
        Args:
            symbol: 交易对符号（平台符号，如 BTC/TAKER）
            targets: 新的价格目标列表
        
        需求：4.7
        """
        # 创建新队列
        new_queue: List[PriceTarget] = []
        current_time = datetime.now(timezone.utc)

        for target in targets:
            # 只添加未过期的目标
            if target.target_time >= current_time and target.is_active:
                heapq.heappush(new_queue, target)

        # 原子性替换
        self._queues[symbol] = new_queue

        logger.info(
            f"Updated priority queue for {symbol}: "
            f"{len(new_queue)} active targets"
        )

    def remove_target(self, symbol: str, target_id: int) -> bool:
        """
        从队列中移除指定的价格目标。
        
        Args:
            symbol: 交易对符号
            target_id: 价格目标 ID
        
        Returns:
            如果成功移除返回 True，否则返回 False
        """
        if symbol not in self._queues:
            return False

        queue = self._queues[symbol]

        # 查找并移除目标
        for i, target in enumerate(queue):
            if target.id == target_id:
                queue.pop(i)
                # 重新堆化
                heapq.heapify(queue)
                logger.info(f"Removed target {target_id} from {symbol} queue")
                return True

        return False

    def cleanup_expired(self) -> int:
        """
        清理所有过期目标。
        
        遍历所有交易对的优先队列，移除 target_time < 当前时间的目标。
        
        Returns:
            清理的过期目标数量
        
        需求：3.6
        """
        current_time = datetime.now(timezone.utc)
        total_cleaned = 0

        for symbol, queue in self._queues.items():
            cleaned = 0
            while queue and queue[0].target_time < current_time:
                heapq.heappop(queue)
                cleaned += 1

            if cleaned > 0:
                logger.debug(f"Cleaned {cleaned} expired targets for {symbol}")
                total_cleaned += cleaned

        if total_cleaned > 0:
            logger.info(f"Total cleaned expired targets: {total_cleaned}")

        return total_cleaned

    async def start_cleanup_task(self) -> None:
        """
        启动定期清理任务。
        
        每分钟执行一次清理过期目标。
        
        需求：3.6
        """
        if self._cleanup_task is not None:
            logger.warning("Cleanup task already running")
            return

        async def cleanup_loop():
            while True:
                try:
                    await asyncio.sleep(self._cleanup_interval)
                    async with self._lock:
                        self.cleanup_expired()
                except asyncio.CancelledError:
                    logger.info("Cleanup task cancelled")
                    break
                except Exception as e:
                    logger.error(f"Error in cleanup task: {e}")

        self._cleanup_task = asyncio.create_task(cleanup_loop())
        logger.info(
            f"Started cleanup task with interval {self._cleanup_interval}s"
        )

    async def stop_cleanup_task(self) -> None:
        """停止定期清理任务。"""
        if self._cleanup_task is not None:
            self._cleanup_task.cancel()
            try:
                await self._cleanup_task
            except asyncio.CancelledError:
                pass
            self._cleanup_task = None
            logger.info("Cleanup task stopped")

    def get_queue_size(self, symbol: str) -> int:
        """
        获取指定交易对的队列大小。
        
        Args:
            symbol: 交易对符号
        
        Returns:
            队列中的目标数量
        """
        return len(self._queues.get(symbol, []))

    def get_all_symbols(self) -> List[str]:
        """
        获取所有有队列的交易对符号。
        
        Returns:
            交易对符号列表
        """
        return list(self._queues.keys())

    def get_total_targets_count(self) -> int:
        """
        获取所有队列中的目标总数。
        
        Returns:
            目标总数
        """
        return sum(len(q) for q in self._queues.values())

    def clear(self) -> None:
        """清空所有队列。"""
        self._queues.clear()
        logger.info("All priority queues cleared")


# 全局优先队列管理器实例
priority_queue_manager = PriorityQueueManager()


# 便捷函数
async def load_price_targets(symbol: Optional[str] = None) -> None:
    """
    从数据库加载价格目标。
    
    Args:
        symbol: 可选，指定交易对符号
    """
    await priority_queue_manager.load_from_db(symbol)


def get_next_target(symbol: str) -> Optional[PriceTarget]:
    """
    获取下一个有效目标。
    
    Args:
        symbol: 交易对符号
    
    Returns:
        下一个有效的价格目标
    """
    return priority_queue_manager.get_next_target(symbol)


def has_future_targets(symbol: str) -> bool:
    """
    检查是否存在未来目标。
    
    Args:
        symbol: 交易对符号
    
    Returns:
        是否存在未来目标
    """
    return priority_queue_manager.has_future_targets(symbol)
