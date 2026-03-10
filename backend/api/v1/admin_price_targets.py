"""
管理员价格目标管理 API 端点

提供管理员专属的价格目标创建、查询、更新和删除接口
仅允许经过身份验证的管理员访问
"""
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_db, get_current_admin
from models.admin import Admin
from schemas.price_target import (
    CreatePriceTargetRequest,
    UpdatePriceTargetRequest,
    PriceTargetResponse,
    PriceTargetListResponse,
)
from schemas.response import SuccessResponse
from services.price_target_service import (
    price_target_service,
    PriceTargetNotFoundError,
    DuplicatePriceTargetError,
    ExpiredPriceTargetError,
)


# 配置日志
logger = logging.getLogger(__name__)

# 创建路由器
router = APIRouter(prefix="/admin/price-targets", tags=["管理员-价格目标管理"])


@router.post(
    "",
    response_model=SuccessResponse[PriceTargetResponse],
    status_code=status.HTTP_201_CREATED,
    summary="创建价格目标",
    description="管理员创建新的价格目标，用于价格引擎的混合价格计算"
)
async def create_price_target(
    request: CreatePriceTargetRequest,
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin)
):
    """
    创建价格目标端点（管理员专属）
    
    Args:
        request: 创建价格目标请求
        session: 数据库会话
        current_admin: 当前认证管理员
    
    Returns:
        SuccessResponse[PriceTargetResponse]: 创建成功的价格目标
    
    Raises:
        HTTPException:
            - 400: 参数验证失败或重复的价格目标
            - 401: 未认证
            - 403: 无管理员权限
    """
    logger.info(
        f"Admin creating price target: symbol={request.symbol}, "
        f"target_time={request.target_time}, admin_id={current_admin.id}"
    )
    
    try:
        price_target = await price_target_service.create_price_target(
            db=session,
            request=request
        )
        
        response = PriceTargetResponse.from_price_target(price_target)
        return SuccessResponse(data=response)
        
    except DuplicatePriceTargetError as e:
        logger.warning(f"Duplicate price target: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "success": False,
                "error": {
                    "code": "DUPLICATE_TARGET",
                    "message": str(e),
                    "details": {
                        "symbol": request.symbol,
                        "target_time": request.target_time.isoformat()
                    }
                }
            }
        )


@router.get(
    "",
    response_model=SuccessResponse[PriceTargetListResponse],
    status_code=status.HTTP_200_OK,
    summary="获取价格目标列表",
    description="管理员获取价格目标列表，支持按交易对和活跃状态过滤，支持分页"
)
async def get_price_targets(
    symbol: Optional[str] = Query(
        None,
        description="按交易对符号过滤（如 BTC/TAKER）",
        examples=["BTC/TAKER", "ETH/TAKER"]
    ),
    is_active: Optional[bool] = Query(
        None,
        description="按活跃状态过滤"
    ),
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
    获取价格目标列表端点（管理员专属）
    
    Args:
        symbol: 按交易对符号过滤（可选）
        is_active: 按活跃状态过滤（可选）
        page: 页码
        limit: 每页数量
        session: 数据库会话
        current_admin: 当前认证管理员
    
    Returns:
        SuccessResponse[PriceTargetListResponse]: 价格目标列表
    """
    logger.info(
        f"Admin fetching price targets: symbol={symbol}, is_active={is_active}, "
        f"page={page}, limit={limit}, admin_id={current_admin.id}"
    )
    
    price_targets, total = await price_target_service.get_price_targets(
        db=session,
        symbol=symbol,
        is_active=is_active,
        page=page,
        limit=limit
    )
    
    response = PriceTargetListResponse.from_price_targets(
        price_targets=price_targets,
        total=total,
        page=page,
        limit=limit
    )
    
    return SuccessResponse(data=response)


@router.put(
    "/{target_id}",
    response_model=SuccessResponse[PriceTargetResponse],
    status_code=status.HTTP_200_OK,
    summary="更新价格目标",
    description="管理员更新指定的价格目标，禁止修改已过期的目标"
)
async def update_price_target(
    target_id: int,
    request: UpdatePriceTargetRequest,
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin)
):
    """
    更新价格目标端点（管理员专属）
    
    Args:
        target_id: 价格目标 ID
        request: 更新价格目标请求
        session: 数据库会话
        current_admin: 当前认证管理员
    
    Returns:
        SuccessResponse[PriceTargetResponse]: 更新后的价格目标
    
    Raises:
        HTTPException:
            - 400: 参数验证失败、重复的价格目标或目标已过期
            - 401: 未认证
            - 403: 无管理员权限
            - 404: 价格目标不存在
    """
    logger.info(
        f"Admin updating price target: id={target_id}, "
        f"target_time={request.target_time}, target_price={request.target_price}, "
        f"admin_id={current_admin.id}"
    )
    
    try:
        price_target = await price_target_service.update_price_target(
            db=session,
            target_id=target_id,
            request=request
        )
        
        response = PriceTargetResponse.from_price_target(price_target)
        return SuccessResponse(data=response)
        
    except PriceTargetNotFoundError as e:
        logger.warning(f"Price target not found: {e}")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "success": False,
                "error": {
                    "code": "TARGET_NOT_FOUND",
                    "message": str(e),
                    "details": {"target_id": target_id}
                }
            }
        )
    except ExpiredPriceTargetError as e:
        logger.warning(f"Cannot update expired price target: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "success": False,
                "error": {
                    "code": "TARGET_EXPIRED",
                    "message": str(e),
                    "details": {"target_id": target_id}
                }
            }
        )
    except DuplicatePriceTargetError as e:
        logger.warning(f"Duplicate price target: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "success": False,
                "error": {
                    "code": "DUPLICATE_TARGET",
                    "message": str(e),
                    "details": {"target_id": target_id}
                }
            }
        )


@router.delete(
    "/{target_id}",
    response_model=SuccessResponse[PriceTargetResponse],
    status_code=status.HTTP_200_OK,
    summary="删除价格目标",
    description="管理员删除指定的价格目标（软删除，设置 is_active=false）"
)
async def delete_price_target(
    target_id: int,
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin)
):
    """
    删除价格目标端点（管理员专属，软删除）
    
    Args:
        target_id: 价格目标 ID
        session: 数据库会话
        current_admin: 当前认证管理员
    
    Returns:
        SuccessResponse[PriceTargetResponse]: 删除后的价格目标
    
    Raises:
        HTTPException:
            - 401: 未认证
            - 403: 无管理员权限
            - 404: 价格目标不存在
    """
    logger.info(
        f"Admin deleting price target: id={target_id}, admin_id={current_admin.id}"
    )
    
    try:
        price_target = await price_target_service.delete_price_target(
            db=session,
            target_id=target_id
        )
        
        response = PriceTargetResponse.from_price_target(price_target)
        return SuccessResponse(data=response)
        
    except PriceTargetNotFoundError as e:
        logger.warning(f"Price target not found: {e}")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "success": False,
                "error": {
                    "code": "TARGET_NOT_FOUND",
                    "message": str(e),
                    "details": {"target_id": target_id}
                }
            }
        )
