import logging
from typing import List, Tuple

from sqlalchemy import select, func, desc
from sqlalchemy.ext.asyncio import AsyncSession

from models.power_level_params import PowerLevelParams
from schemas.power_level_params import PowerLevelParamsUpdate


logger = logging.getLogger(__name__)


class PowerLevelParamsNotFoundError(Exception):
    pass


class PowerLevelParamsService:
    async def get_power_level_params_list(
        self,
        db: AsyncSession,
        page: int = 1,
        limit: int = 20,
    ) -> Tuple[List[PowerLevelParams], int]:
        query = (
            select(PowerLevelParams)
            .order_by(desc(PowerLevelParams.level))
        )

        count_query = select(func.count()).select_from(query.subquery())
        total = await db.scalar(count_query) or 0

        result = await db.execute(
            query.offset((page - 1) * limit).limit(limit)
        )
        items = result.scalars().all()

        return list(items), total

    async def update_power_level_params(
        self,
        db: AsyncSession,
        params_id: int,
        data: PowerLevelParamsUpdate,
    ) -> PowerLevelParams:
        result = await db.execute(
            select(PowerLevelParams).where(PowerLevelParams.id == params_id)
        )
        params = result.scalar_one_or_none()

        if not params:
            raise PowerLevelParamsNotFoundError(
                f"Power level params with id {params_id} not found"
            )

        update_data = data.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(params, field, value)

        await db.commit()
        await db.refresh(params)
        return params


power_level_params_service = PowerLevelParamsService()

