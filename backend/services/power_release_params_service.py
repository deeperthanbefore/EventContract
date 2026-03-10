from typing import Tuple, List

from sqlalchemy import select, func, desc
from sqlalchemy.ext.asyncio import AsyncSession

from models.power_release_params import PowerReleaseParams
from schemas.power_release_params import (
    PowerReleaseParamsCreate,
    PowerReleaseParamsUpdate,
)


class PowerReleaseParamsNotFoundError(Exception):
    pass


class PowerReleaseParamsService:
    async def create_power_release_params(
        self,
        db: AsyncSession,
        request: PowerReleaseParamsCreate,
    ) -> PowerReleaseParams:
        item = PowerReleaseParams(
            start_amount=request.start_amount,
            end_amount=request.end_amount,
            ratio=request.ratio,
            delete_status=0,
        )
        db.add(item)
        await db.commit()
        await db.refresh(item)
        return item

    async def get_power_release_params_list(
        self,
        db: AsyncSession,
        page: int = 1,
        limit: int = 20,
    ) -> Tuple[List[PowerReleaseParams], int]:
        query = (
            select(PowerReleaseParams)
            .where(PowerReleaseParams.delete_status == 0)
            .order_by(desc(PowerReleaseParams.updated_at))
        )
        count_query = select(func.count()).select_from(query.subquery())
        total = await db.scalar(count_query) or 0
        result = await db.execute(query.offset((page - 1) * limit).limit(limit))
        items = result.scalars().all()
        return list(items), total

    async def update_power_release_params(
        self,
        db: AsyncSession,
        params_id: int,
        request: PowerReleaseParamsUpdate,
    ) -> PowerReleaseParams:
        result = await db.execute(
            select(PowerReleaseParams).where(
                PowerReleaseParams.id == params_id,
                PowerReleaseParams.delete_status == 0,
            )
        )
        item = result.scalar_one_or_none()
        if not item:
            raise PowerReleaseParamsNotFoundError(
                f"Power release params with id {params_id} not found"
            )
        update_data = request.model_dump(exclude_unset=True)
        for k, v in update_data.items():
            setattr(item, k, v)
        await db.commit()
        await db.refresh(item)
        return item

    async def delete_power_release_params(
        self,
        db: AsyncSession,
        params_id: int,
    ) -> PowerReleaseParams:
        result = await db.execute(
            select(PowerReleaseParams).where(
                PowerReleaseParams.id == params_id,
                PowerReleaseParams.delete_status == 0,
            )
        )
        item = result.scalar_one_or_none()
        if not item:
            raise PowerReleaseParamsNotFoundError(
                f"Power release params with id {params_id} not found"
            )
        item.delete_status = 1
        await db.commit()
        await db.refresh(item)
        return item


power_release_params_service = PowerReleaseParamsService()

