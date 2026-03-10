"""
价格目标服务模块

提供价格目标的创建、查询、更新和删除的业务逻辑
"""
import logging
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional, Tuple, List
import msgspec

from sqlalchemy import select, func, and_
from sqlalchemy.ext.asyncio import AsyncSession

from models.price_target import PriceTarget
from schemas.price_target import (
    CreatePriceTargetRequest,
    UpdatePriceTargetRequest,
    PriceTargetResponse,
    PriceTargetListResponse,
)
from redis_client import redis_client

# 配置日志
logger = logging.getLogger(__name__)
logger.info("price_target_service JSON backend selected: msgspec")

# Redis Pub/Sub 频道名称
PRICE_TARGETS_UPDATE_CHANNEL = "price_targets_update"


def _json_dumps(payload: object) -> str:
    return msgspec.json.encode(payload).decode("utf-8")


class PriceTargetNotFoundError(Exception):
    """价格目标不存在错误"""
    pass


class DuplicatePriceTargetError(Exception):
    """重复的价格目标错误"""
    pass


class ExpiredPriceTargetError(Exception):
    """已过期的价格目标错误"""
    pass


class PriceTargetService:
    """
    价格目标服务类
    
    提供价格目标相关的业务逻辑处理，包括：
    - 创建价格目标
    - 查询价格目标列表
    - 更新价格目标
    - 删除价格目标（软删除）
    """

    async def _publish_price_target_update(
        self,
        symbol: str,
        action: str
    ) -> bool:
        """
        发布价格目标更新通知到 Redis Pub/Sub
        
        Args:
            symbol: 平台市场符号（如 BTC/TAKER）
            action: 操作类型（create、update、delete）
        
        Returns:
            bool: 是否发布成功
        """
        if not redis_client.is_connected:
            logger.warning(
                f"Redis 未连接，无法发布价格目标更新通知: "
                f"symbol={symbol}, action={action}"
            )
            return False
        
        try:
            message = _json_dumps({
                "symbol": symbol,
                "action": action,
                "timestamp": datetime.now(timezone.utc).isoformat()
            })
            
            # 使用 Redis 客户端的底层连接发布消息
            if redis_client._client:
                await redis_client._client.publish(
                    PRICE_TARGETS_UPDATE_CHANNEL,
                    message
                )
                logger.info(
                    f"已发布价格目标更新通知: channel={PRICE_TARGETS_UPDATE_CHANNEL}, "
                    f"symbol={symbol}, action={action}"
                )
                return True
            return False
            
        except Exception as e:
            logger.error(
                f"发布价格目标更新通知失败: {e}",
                extra={
                    "symbol": symbol,
                    "action": action,
                    "error_type": type(e).__name__
                }
            )
            return False
    
    async def create_price_target(
        self,
        db: AsyncSession,
        request: CreatePriceTargetRequest
    ) -> PriceTarget:
        """
        创建价格目标
        
        业务流程：
        1. 验证请求参数（由 Schema 完成）
        2. 检查同一市场同一时间点是否已存在活跃目标
        3. 创建价格目标记录
        4. 发布 Redis 通知
        
        Args:
            db: 数据库会话
            request: 创建价格目标请求
        
        Returns:
            PriceTarget: 创建的价格目标记录
        
        Raises:
            DuplicatePriceTargetError: 同一市场同一时间点已存在活跃目标
        
        Note:
            - 使用数据库事务确保原子性
            - 创建成功后发布 Redis 通知
        """
        logger.info(
            f"Creating price target: symbol={request.symbol}, "
            f"target_time={request.target_time}, target_price={request.target_price}"
        )
        
        # 检查同一市场同一时间点是否已存在活跃目标
        existing = await db.execute(
            select(PriceTarget).where(
                and_(
                    PriceTarget.symbol == request.symbol,
                    PriceTarget.target_time == request.target_time,
                    PriceTarget.is_active == True
                )
            )
        )
        existing_target = existing.scalar_one_or_none()
        
        if existing_target:
            logger.warning(
                f"Duplicate price target: symbol={request.symbol}, "
                f"target_time={request.target_time}"
            )
            raise DuplicatePriceTargetError(
                f"该市场在该时间点已存在价格目标: "
                f"symbol={request.symbol}, target_time={request.target_time}"
            )
        
        # 创建价格目标记录
        now = datetime.now(timezone.utc)
        price_target = PriceTarget(
            symbol=request.symbol,
            target_time=request.target_time,
            target_price=request.target_price,
            is_active=True,
            created_at=now,
            updated_at=now
        )
        
        db.add(price_target)
        await db.commit()  # 提交事务，确保数据对其他会话可见
        await db.refresh(price_target)  # 刷新以获取数据库生成的字段
        
        logger.info(
            f"Price target created successfully: id={price_target.id}, "
            f"symbol={price_target.symbol}"
        )
        
        # 发布 Redis 通知（事务已提交，price_engine 可以查询到数据）
        await self._publish_price_target_update(request.symbol, "create")
        
        return price_target

    async def get_price_targets(
        self,
        db: AsyncSession,
        symbol: Optional[str] = None,
        is_active: Optional[bool] = None,
        page: int = 1,
        limit: int = 20
    ) -> Tuple[List[PriceTarget], int]:
        """
        获取价格目标列表
        
        Args:
            db: 数据库会话
            symbol: 按交易对符号过滤（可选）
            is_active: 按活跃状态过滤（可选）
            page: 页码（从 1 开始）
            limit: 每页数量（默认 20，最大 100）
        
        Returns:
            Tuple[List[PriceTarget], int]: (价格目标列表, 总数量)
        
        Note:
            - 按 target_time 降序排列（最新的在前）
            - 支持分页
        """
        logger.info(
            f"Fetching price targets: symbol={symbol}, is_active={is_active}, "
            f"page={page}, limit={limit}"
        )
        
        # 构建基础查询
        base_query = select(PriceTarget)
        count_query = select(func.count(PriceTarget.id))
        
        # 添加过滤条件
        filters = []
        if symbol is not None:
            filters.append(PriceTarget.symbol == symbol)
        if is_active is not None:
            filters.append(PriceTarget.is_active == is_active)
        
        if filters:
            base_query = base_query.where(and_(*filters))
            count_query = count_query.where(and_(*filters))
        
        # 获取总数
        total_result = await db.execute(count_query)
        total = total_result.scalar() or 0
        
        # 添加排序和分页
        offset = (page - 1) * limit
        query = base_query.order_by(PriceTarget.target_time.desc()).offset(offset).limit(limit)
        
        # 执行查询
        result = await db.execute(query)
        price_targets = list(result.scalars().all())
        
        logger.info(
            f"Found {len(price_targets)} price targets (total: {total})"
        )
        
        return price_targets, total
    
    async def get_price_target_by_id(
        self,
        db: AsyncSession,
        target_id: int
    ) -> Optional[PriceTarget]:
        """
        根据 ID 获取价格目标
        
        Args:
            db: 数据库会话
            target_id: 价格目标 ID
        
        Returns:
            Optional[PriceTarget]: 价格目标记录，不存在返回 None
        """
        result = await db.execute(
            select(PriceTarget).where(PriceTarget.id == target_id)
        )
        return result.scalar_one_or_none()

    async def update_price_target(
        self,
        db: AsyncSession,
        target_id: int,
        request: UpdatePriceTargetRequest
    ) -> PriceTarget:
        """
        更新价格目标
        
        业务流程：
        1. 查找价格目标
        2. 验证目标未过期
        3. 检查新时间点是否与其他活跃目标冲突
        4. 更新价格目标记录
        5. 发布 Redis 通知
        
        Args:
            db: 数据库会话
            target_id: 价格目标 ID
            request: 更新价格目标请求
        
        Returns:
            PriceTarget: 更新后的价格目标记录
        
        Raises:
            PriceTargetNotFoundError: 价格目标不存在
            ExpiredPriceTargetError: 价格目标已过期，禁止修改
            DuplicatePriceTargetError: 新时间点与其他活跃目标冲突
        
        Note:
            - 禁止修改已过期的目标（当前时间 >= target_time）
            - symbol 不可修改
        """
        logger.info(
            f"Updating price target: id={target_id}, "
            f"target_time={request.target_time}, target_price={request.target_price}"
        )
        
        # 查找价格目标
        price_target = await self.get_price_target_by_id(db, target_id)
        if price_target is None:
            logger.warning(f"Price target not found: id={target_id}")
            raise PriceTargetNotFoundError(f"价格目标不存在: id={target_id}")
        
        # 验证目标未过期
        now = datetime.now(timezone.utc)
        if price_target.target_time <= now:
            logger.warning(
                f"Cannot update expired price target: id={target_id}, "
                f"target_time={price_target.target_time}"
            )
            raise ExpiredPriceTargetError(
                f"禁止修改已过期的价格目标: id={target_id}, "
                f"target_time={price_target.target_time}"
            )
        
        # 如果更新了 target_time，检查是否与其他活跃目标冲突
        if request.target_time is not None and request.target_time != price_target.target_time:
            existing = await db.execute(
                select(PriceTarget).where(
                    and_(
                        PriceTarget.symbol == price_target.symbol,
                        PriceTarget.target_time == request.target_time,
                        PriceTarget.is_active == True,
                        PriceTarget.id != target_id  # 排除自身
                    )
                )
            )
            existing_target = existing.scalar_one_or_none()
            
            if existing_target:
                logger.warning(
                    f"Duplicate price target: symbol={price_target.symbol}, "
                    f"target_time={request.target_time}"
                )
                raise DuplicatePriceTargetError(
                    f"该市场在该时间点已存在价格目标: "
                    f"symbol={price_target.symbol}, target_time={request.target_time}"
                )
        
        # 更新字段
        if request.target_time is not None:
            price_target.target_time = request.target_time
        if request.target_price is not None:
            price_target.target_price = request.target_price
        price_target.updated_at = now
        
        await db.commit()  # 提交事务，确保数据对其他会话可见
        await db.refresh(price_target)
        
        logger.info(
            f"Price target updated successfully: id={price_target.id}, "
            f"symbol={price_target.symbol}"
        )
        
        # 发布 Redis 通知（事务已提交，price_engine 可以查询到数据）
        await self._publish_price_target_update(price_target.symbol, "update")
        
        return price_target

    async def delete_price_target(
        self,
        db: AsyncSession,
        target_id: int
    ) -> PriceTarget:
        """
        删除价格目标（软删除）
        
        业务流程：
        1. 查找价格目标
        2. 设置 is_active=False
        3. 发布 Redis 通知
        
        Args:
            db: 数据库会话
            target_id: 价格目标 ID
        
        Returns:
            PriceTarget: 删除后的价格目标记录
        
        Raises:
            PriceTargetNotFoundError: 价格目标不存在
        
        Note:
            - 使用软删除（is_active=False）而非硬删除
            - 已删除的目标可以重新创建相同时间点的新目标
        """
        logger.info(f"Deleting price target: id={target_id}")
        
        # 查找价格目标
        price_target = await self.get_price_target_by_id(db, target_id)
        if price_target is None:
            logger.warning(f"Price target not found: id={target_id}")
            raise PriceTargetNotFoundError(f"价格目标不存在: id={target_id}")
        
        # 软删除
        price_target.is_active = False
        price_target.updated_at = datetime.now(timezone.utc)
        
        # 保存 symbol 用于通知（commit 后可能需要）
        symbol = price_target.symbol
        
        await db.commit()  # 提交事务，确保数据对其他会话可见
        await db.refresh(price_target)
        
        logger.info(
            f"Price target deleted successfully: id={price_target.id}, "
            f"symbol={price_target.symbol}"
        )
        
        # 发布 Redis 通知（事务已提交，price_engine 可以查询到数据）
        await self._publish_price_target_update(symbol, "delete")
        
        return price_target


# 创建全局服务实例
price_target_service = PriceTargetService()
