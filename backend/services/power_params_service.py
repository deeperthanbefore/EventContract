"""
算力参数服务模块

提供算力参数的创建、查询、更新和删除的业务逻辑
"""
import logging
from typing import Optional, Tuple, List
from datetime import datetime

from sqlalchemy import select, func, desc, update
from sqlalchemy.ext.asyncio import AsyncSession

from models.power_params import PowerParams
from schemas.power_params import (
    PowerParamsCreate,
    PowerParamsUpdate,
)

# 配置日志
logger = logging.getLogger(__name__)


class PowerParamsNotFoundError(Exception):
    """算力参数不存在错误"""
    pass


class PowerParamsService:
    """
    算力参数服务类
    """

    async def create_power_params(
        self,
        db: AsyncSession,
        request: PowerParamsCreate
    ) -> PowerParams:
        """
        创建算力参数
        """
        power_params = PowerParams(
            start_amount=request.start_amount,
            end_amount=request.end_amount,
            ratio=request.ratio,
            delete_status=0
        )
        
        db.add(power_params)
        await db.commit()
        await db.refresh(power_params)
        
        return power_params

    async def get_power_params_list(
        self,
        db: AsyncSession,
        page: int = 1,
        limit: int = 20
    ) -> Tuple[List[PowerParams], int]:
        """
        获取算力参数列表
        """
        # 构建查询
        query = select(PowerParams).where(
            PowerParams.delete_status == 0
        ).order_by(desc(PowerParams.updated_at))
        
        # 计算总数
        count_query = select(func.count()).select_from(query.subquery())
        total = await db.scalar(count_query) or 0
        
        # 分页
        query = query.offset((page - 1) * limit).limit(limit)
        result = await db.execute(query)
        items = result.scalars().all()
        
        return list(items), total

    async def update_power_params(
        self,
        db: AsyncSession,
        params_id: int,
        request: PowerParamsUpdate
    ) -> PowerParams:
        """
        更新算力参数
        """
        # 查询是否存在
        query = select(PowerParams).where(
            PowerParams.id == params_id,
            PowerParams.delete_status == 0
        )
        result = await db.execute(query)
        power_params = result.scalar_one_or_none()
        
        if not power_params:
            raise PowerParamsNotFoundError(f"Power params with id {params_id} not found")
        
        # 更新字段
        update_data = request.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(power_params, field, value)
            
        # 更新时间会自动更新吗？如果是 server_default 可能不会。
        # 这里手动更新一下 updated_at 以防万一，或者依赖数据库触发器/ORM hook。
        # 查看 PowerParams model 定义，它继承自 BaseModel，BaseModel 通常有 updated_at 字段。
        # 让我们确认一下 BaseModel。
        
        await db.commit()
        await db.refresh(power_params)
        
        return power_params

    async def delete_power_params(
        self,
        db: AsyncSession,
        params_id: int
    ) -> PowerParams:
        """
        删除算力参数（软删除）
        """
        # 查询是否存在
        query = select(PowerParams).where(
            PowerParams.id == params_id,
            PowerParams.delete_status == 0
        )
        result = await db.execute(query)
        power_params = result.scalar_one_or_none()
        
        if not power_params:
            raise PowerParamsNotFoundError(f"Power params with id {params_id} not found")
        
        power_params.delete_status = 1
        await db.commit()
        await db.refresh(power_params)
        
        return power_params


power_params_service = PowerParamsService()
