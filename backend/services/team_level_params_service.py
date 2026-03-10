import logging
from typing import List, Tuple

from sqlalchemy import select, func, desc
from sqlalchemy.ext.asyncio import AsyncSession

from models.team_level_param import TeamLevelParam
from schemas.team_level_params import TeamLevelParamsUpdate


logger = logging.getLogger(__name__)


class TeamLevelParamsNotFoundError(Exception):
    pass


class TeamLevelParamsService:
    async def get_team_level_params_list(
        self,
        db: AsyncSession,
        page: int = 1,
        limit: int = 20,
    ) -> Tuple[List[TeamLevelParam], int]:
        query = select(TeamLevelParam).order_by(desc(TeamLevelParam.level))

        count_query = select(func.count()).select_from(query.subquery())
        total = await db.scalar(count_query) or 0

        result = await db.execute(
            query.offset((page - 1) * limit).limit(limit)
        )
        items = result.scalars().all()

        return list(items), total

    async def update_team_level_params(
        self,
        db: AsyncSession,
        params_id: int,
        data: TeamLevelParamsUpdate,
    ) -> TeamLevelParam:
        result = await db.execute(
            select(TeamLevelParam).where(TeamLevelParam.id == params_id)
        )
        params = result.scalar_one_or_none()

        if not params:
            raise TeamLevelParamsNotFoundError(
                f"Team level params with id {params_id} not found"
            )

        update_data = data.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(params, field, value)

        await db.commit()
        await db.refresh(params)
        return params


team_level_params_service = TeamLevelParamsService()
