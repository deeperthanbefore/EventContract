from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_db, get_current_admin
from models.admin import Admin
from schemas.power_release_params import (
    PowerReleaseParamsCreate,
    PowerReleaseParamsUpdate,
    PowerReleaseParamsResponse,
    PowerReleaseParamsListResponse,
)
from schemas.response import SuccessResponse
from services.power_release_params_service import (
    power_release_params_service,
    PowerReleaseParamsNotFoundError,
)


router = APIRouter(prefix="/admin/power-release-params", tags=["管理员-算力释放参数管理"])


@router.post(
    "",
    response_model=SuccessResponse[PowerReleaseParamsResponse],
    status_code=status.HTTP_201_CREATED,
    summary="创建算力释放参数",
)
async def create_power_release_params(
    request: PowerReleaseParamsCreate,
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    item = await power_release_params_service.create_power_release_params(
        db=session, request=request
    )
    return SuccessResponse(data=PowerReleaseParamsResponse.from_orm(item))


@router.get(
    "",
    response_model=SuccessResponse[PowerReleaseParamsListResponse],
    status_code=status.HTTP_200_OK,
    summary="获取算力释放参数列表",
)
async def get_power_release_params_list(
    page: int = Query(1, ge=1, description="页码"),
    limit: int = Query(20, ge=1, le=100, description="每页数量"),
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    items, total = await power_release_params_service.get_power_release_params_list(
        db=session, page=page, limit=limit
    )
    response = PowerReleaseParamsListResponse(
        total=total, items=[PowerReleaseParamsResponse.from_orm(i) for i in items]
    )
    return SuccessResponse(data=response)


@router.put(
    "/{params_id}",
    response_model=SuccessResponse[PowerReleaseParamsResponse],
    status_code=status.HTTP_200_OK,
    summary="更新算力释放参数",
)
async def update_power_release_params(
    params_id: int,
    request: PowerReleaseParamsUpdate,
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    try:
        item = await power_release_params_service.update_power_release_params(
            db=session, params_id=params_id, request=request
        )
        return SuccessResponse(data=PowerReleaseParamsResponse.from_orm(item))
    except PowerReleaseParamsNotFoundError as e:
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


@router.delete(
    "/{params_id}",
    response_model=SuccessResponse[PowerReleaseParamsResponse],
    status_code=status.HTTP_200_OK,
    summary="删除算力释放参数",
)
async def delete_power_release_params(
    params_id: int,
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    try:
        item = await power_release_params_service.delete_power_release_params(
            db=session, params_id=params_id
        )
        return SuccessResponse(data=PowerReleaseParamsResponse.from_orm(item))
    except PowerReleaseParamsNotFoundError as e:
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

