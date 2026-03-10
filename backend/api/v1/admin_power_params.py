"""
管理员算力参数管理 API 端点

提供管理员专属的算力参数创建、查询、更新和删除接口
仅允许经过身份验证的管理员访问
"""
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_db, get_current_admin
from models.admin import Admin
from schemas.power_params import (
    PowerParamsCreate,
    PowerParamsUpdate,
    PowerParamsResponse,
    PowerParamsListResponse,
)
from schemas.response import SuccessResponse
from services.power_params_service import (
    power_params_service,
    PowerParamsNotFoundError,
)


# 配置日志
logger = logging.getLogger(__name__)

# 创建路由器
router = APIRouter(prefix="/admin/power-params", tags=["管理员-算力参数管理"])


@router.post(
    "",
    response_model=SuccessResponse[PowerParamsResponse],
    status_code=status.HTTP_201_CREATED,
    summary="创建算力参数",
    description="管理员创建新的算力参数"
)
async def create_power_params(
    request: PowerParamsCreate,
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin)
):
    """
    创建算力参数端点（管理员专属）
    """
    logger.info(
        f"Admin creating power params: start={request.start_amount}, "
        f"end={request.end_amount}, ratio={request.ratio}, admin_id={current_admin.id}"
    )
    
    power_params = await power_params_service.create_power_params(
        db=session,
        request=request
    )
    
    response = PowerParamsResponse.from_orm(power_params)
    return SuccessResponse(data=response)


@router.get(
    "",
    response_model=SuccessResponse[PowerParamsListResponse],
    status_code=status.HTTP_200_OK,
    summary="获取算力参数列表",
    description="管理员获取算力参数列表，支持分页"
)
async def get_power_params_list(
    page: int = Query(
        1,
        ge=1,
        description="页码（从 1 开始）"
    ),
    limit: int = Query(
        20,
        ge=1,
        le=100,
        description="每页数量（默认 20，最大 100）"
    ),
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin)
):
    """
    获取算力参数列表端点（管理员专属）
    """
    logger.info(
        f"Admin fetching power params list: page={page}, limit={limit}, "
        f"admin_id={current_admin.id}"
    )
    
    items, total = await power_params_service.get_power_params_list(
        db=session,
        page=page,
        limit=limit
    )
    
    response_items = [PowerParamsResponse.from_orm(item) for item in items]
    
    response = PowerParamsListResponse(
        total=total,
        items=response_items
    )
    
    return SuccessResponse(data=response)


@router.put(
    "/{params_id}",
    response_model=SuccessResponse[PowerParamsResponse],
    status_code=status.HTTP_200_OK,
    summary="更新算力参数",
    description="管理员更新指定的算力参数"
)
async def update_power_params(
    params_id: int,
    request: PowerParamsUpdate,
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin)
):
    """
    更新算力参数端点（管理员专属）
    """
    logger.info(
        f"Admin updating power params: id={params_id}, admin_id={current_admin.id}"
    )
    
    try:
        power_params = await power_params_service.update_power_params(
            db=session,
            params_id=params_id,
            request=request
        )
        
        response = PowerParamsResponse.from_orm(power_params)
        return SuccessResponse(data=response)
        
    except PowerParamsNotFoundError as e:
        logger.warning(f"Power params not found: {e}")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "success": False,
                "error": {
                    "code": "PARAMS_NOT_FOUND",
                    "message": str(e),
                    "details": {"params_id": params_id}
                }
            }
        )


@router.delete(
    "/{params_id}",
    response_model=SuccessResponse[PowerParamsResponse],
    status_code=status.HTTP_200_OK,
    summary="删除算力参数",
    description="管理员删除指定的算力参数（软删除）"
)
async def delete_power_params(
    params_id: int,
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin)
):
    """
    删除算力参数端点（管理员专属，软删除）
    """
    logger.info(
        f"Admin deleting power params: id={params_id}, admin_id={current_admin.id}"
    )
    
    try:
        power_params = await power_params_service.delete_power_params(
            db=session,
            params_id=params_id
        )
        
        response = PowerParamsResponse.from_orm(power_params)
        return SuccessResponse(data=response)
        
    except PowerParamsNotFoundError as e:
        logger.warning(f"Power params not found: {e}")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "success": False,
                "error": {
                    "code": "PARAMS_NOT_FOUND",
                    "message": str(e),
                    "details": {"params_id": params_id}
                }
            }
        )
