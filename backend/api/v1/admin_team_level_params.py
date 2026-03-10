import logging

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_db, get_current_admin
from models.admin import Admin
from schemas.team_level_params import (
    TeamLevelParamsResponse,
    TeamLevelParamsListResponse,
    TeamLevelParamsUpdate,
)
from schemas.response import SuccessResponse
from services.team_level_params_service import (
    team_level_params_service,
    TeamLevelParamsNotFoundError,
)


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/admin/team-level-params",
    tags=["管理员-交易等级参数管理"],
)


@router.get(
    "",
    response_model=SuccessResponse[TeamLevelParamsListResponse],
    status_code=status.HTTP_200_OK,
    summary="获取交易等级参数列表",
)
async def get_team_level_params_list(
    page: int = Query(1, ge=1, description="页码"),
    limit: int = Query(20, ge=1, le=100, description="每页数量"),
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    items, total = await team_level_params_service.get_team_level_params_list(
        db=session,
        page=page,
        limit=limit,
    )
    response_items = [TeamLevelParamsResponse.from_orm(i) for i in items]
    response = TeamLevelParamsListResponse(
        total=total,
        items=response_items,
    )
    return SuccessResponse(data=response)


@router.put(
    "/{params_id}",
    response_model=SuccessResponse[TeamLevelParamsResponse],
    status_code=status.HTTP_200_OK,
    summary="更新交易等级参数（仅支持 requisite、reward_ratio）",
)
async def update_team_level_params(
    params_id: int,
    request: TeamLevelParamsUpdate,
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    try:
        params = await team_level_params_service.update_team_level_params(
            db=session,
            params_id=params_id,
            data=request,
        )
        response = TeamLevelParamsResponse.from_orm(params)
        return SuccessResponse(data=response)
    except TeamLevelParamsNotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "success": False,
                "error": {
                    "code": "PARAMS_NOT_FOUND",
                    "message": str(e),
                    "details": {"params_id": params_id},
                },
            },
        )
