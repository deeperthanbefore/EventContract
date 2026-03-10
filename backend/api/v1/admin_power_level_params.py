import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_db, get_current_admin
from models.admin import Admin
from schemas.power_level_params import (
    PowerLevelParamsResponse,
    PowerLevelParamsListResponse,
    PowerLevelParamsUpdate,
)
from schemas.response import SuccessResponse
from services.power_level_params_service import (
    power_level_params_service,
    PowerLevelParamsNotFoundError,
)


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/admin/power-level-params",
    tags=["管理员-算力等级参数管理"],
)


@router.get(
    "",
    response_model=SuccessResponse[PowerLevelParamsListResponse],
    status_code=status.HTTP_200_OK,
    summary="获取算力等级参数列表",
)
async def get_power_level_params_list(
    page: int = Query(1, ge=1, description="页码"),
    limit: int = Query(20, ge=1, le=100, description="每页数量"),
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    items, total = await power_level_params_service.get_power_level_params_list(
        db=session,
        page=page,
        limit=limit,
    )
    response_items = [PowerLevelParamsResponse.from_orm(i) for i in items]
    response = PowerLevelParamsListResponse(
        total=total,
        items=response_items,
    )
    return SuccessResponse(data=response)


@router.put(
    "/{params_id}",
    response_model=SuccessResponse[PowerLevelParamsResponse],
    status_code=status.HTTP_200_OK,
    summary="更新算力等级参数",
)
async def update_power_level_params(
    params_id: int,
    request: PowerLevelParamsUpdate,
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    try:
        params = await power_level_params_service.update_power_level_params(
            db=session,
            params_id=params_id,
            data=request,
        )
        response = PowerLevelParamsResponse.from_orm(params)
        return SuccessResponse(data=response)
    except PowerLevelParamsNotFoundError as e:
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

