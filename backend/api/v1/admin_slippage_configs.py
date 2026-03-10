"""
管理员滑点配置管理 API 端点

提供管理员专属的滑点配置创建、查询、更新和删除接口
仅允许经过身份验证的管理员访问
"""
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_db, get_current_admin
from models.admin import Admin
from schemas.slippage_config import (
    CreateSlippageConfigRequest,
    UpdateSlippageConfigRequest,
    SlippageConfigResponse,
    SlippageConfigListResponse,
)
from schemas.response import SuccessResponse
from services.slippage_service import (
    slippage_service,
    SlippageConfigNotFoundError,
)


# 配置日志
logger = logging.getLogger(__name__)

# 创建路由器
router = APIRouter(prefix="/admin/slippage-configs", tags=["管理员-滑点配置管理"])


@router.post(
    "",
    response_model=SuccessResponse[SlippageConfigResponse],
    status_code=status.HTTP_201_CREATED,
    summary="创建滑点配置",
    description="管理员创建新的滑点配置，用于即时合约交易的滑点计算"
)
async def create_slippage_config(
    request: CreateSlippageConfigRequest,
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin)
):
    """
    创建滑点配置端点（管理员专属）
    
    Args:
        request: 创建滑点配置请求
        session: 数据库会话
        current_admin: 当前认证管理员
    
    Returns:
        SuccessResponse[SlippageConfigResponse]: 创建成功的滑点配置
    
    Raises:
        HTTPException:
            - 400: 参数验证失败或配置无效
            - 401: 未认证
            - 403: 无管理员权限
    """
    logger.info(
        f"Admin creating slippage config: type={request.type}, level={request.level}, "
        f"min_amount={request.min_amount}, max_amount={request.max_amount}, "
        f"admin_id={current_admin.id}"
    )
    
    try:
        # 创建滑点配置
        slippage_config = await slippage_service.create_slippage_config(
            db=session,
            request=request
        )
        
        # 转换为响应模型
        response = SlippageConfigResponse.model_validate(slippage_config)
        return SuccessResponse(data=response)
        
    except ValueError as e:
        logger.warning(f"Invalid slippage config: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "success": False,
                "error": {
                    "code": "INVALID_CONFIG",
                    "message": str(e),
                    "details": {
                        "min_amount": request.min_amount,
                        "max_amount": request.max_amount
                    }
                }
            }
        )


@router.get(
    "",
    response_model=SuccessResponse[SlippageConfigListResponse],
    status_code=status.HTTP_200_OK,
    summary="获取滑点配置列表",
    description="管理员获取滑点配置列表，支持按类型和代币符号过滤，支持分页"
)
async def get_slippage_configs(
    type: Optional[int] = Query(
        None,
        description="按仓位类型过滤（0=普通仓位, 1=AI预测仓位）",
        examples=[0, 1]
    ),
    token_symbol: Optional[str] = Query(
        None,
        description="按代币符号过滤（如 TAKER, USDT）",
        examples=["TAKER"]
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
    获取滑点配置列表端点（管理员专属）
    
    Args:
        type: 按仓位类型过滤（可选）
        token_symbol: 按代币符号过滤（可选）
        page: 页码
        limit: 每页数量
        session: 数据库会话
        current_admin: 当前认证管理员
    
    Returns:
        SuccessResponse[SlippageConfigListResponse]: 滑点配置列表
    """
    logger.info(
        f"Admin fetching slippage configs: type={type}, token_symbol={token_symbol}, "
        f"page={page}, limit={limit}, admin_id={current_admin.id}"
    )
    
    # 获取滑点配置列表
    slippage_configs, total = await slippage_service.get_slippage_configs(
        db=session,
        type=type,
        token_symbol=token_symbol,
        page=page,
        limit=limit
    )
    
    # 转换为响应模型
    response = SlippageConfigListResponse.from_slippage_configs(
        slippage_configs=slippage_configs,
        total=total,
        page=page,
        limit=limit
    )
    
    return SuccessResponse(data=response)


@router.get(
    "/{slippage_config_id}",
    response_model=SuccessResponse[SlippageConfigResponse],
    status_code=status.HTTP_200_OK,
    summary="获取单个滑点配置",
    description="管理员获取指定ID的滑点配置详情"
)
async def get_slippage_config(
    slippage_config_id: int,
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin)
):
    """
    获取单个滑点配置端点（管理员专属）
    
    Args:
        slippage_config_id: 滑点配置ID
        session: 数据库会话
        current_admin: 当前认证管理员
    
    Returns:
        SuccessResponse[SlippageConfigResponse]: 滑点配置详情
    
    Raises:
        HTTPException:
            - 401: 未认证
            - 403: 无管理员权限
            - 404: 滑点配置不存在
    """
    logger.info(
        f"Admin fetching slippage config: id={slippage_config_id}, admin_id={current_admin.id}"
    )
    
    try:
        # 获取滑点配置
        slippage_config = await slippage_service.get_slippage_config(
            db=session,
            slippage_config_id=slippage_config_id
        )
        
        # 转换为响应模型
        response = SlippageConfigResponse.model_validate(slippage_config)
        return SuccessResponse(data=response)
        
    except SlippageConfigNotFoundError as e:
        logger.warning(f"Slippage config not found: {e}")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "success": False,
                "error": {
                    "code": "CONFIG_NOT_FOUND",
                    "message": str(e),
                    "details": {
                        "slippage_config_id": slippage_config_id
                    }
                }
            }
        )


@router.put(
    "/{slippage_config_id}",
    response_model=SuccessResponse[SlippageConfigResponse],
    status_code=status.HTTP_200_OK,
    summary="更新滑点配置",
    description="管理员更新指定ID的滑点配置"
)
async def update_slippage_config(
    slippage_config_id: int,
    request: UpdateSlippageConfigRequest,
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin)
):
    """
    更新滑点配置端点（管理员专属）
    
    Args:
        slippage_config_id: 滑点配置ID
        request: 更新滑点配置请求
        session: 数据库会话
        current_admin: 当前认证管理员
    
    Returns:
        SuccessResponse[SlippageConfigResponse]: 更新后的滑点配置
    
    Raises:
        HTTPException:
            - 400: 参数验证失败或配置无效
            - 401: 未认证
            - 403: 无管理员权限
            - 404: 滑点配置不存在
    """
    logger.info(
        f"Admin updating slippage config: id={slippage_config_id}, type={request.type}, "
        f"level={request.level}, min_amount={request.min_amount}, max_amount={request.max_amount}, "
        f"admin_id={current_admin.id}"
    )
    
    try:
        # 更新滑点配置
        slippage_config = await slippage_service.update_slippage_config(
            db=session,
            slippage_config_id=slippage_config_id,
            request=request
        )
        
        # 转换为响应模型
        response = SlippageConfigResponse.model_validate(slippage_config)
        return SuccessResponse(data=response)
        
    except SlippageConfigNotFoundError as e:
        logger.warning(f"Slippage config not found: {e}")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "success": False,
                "error": {
                    "code": "CONFIG_NOT_FOUND",
                    "message": str(e),
                    "details": {
                        "slippage_config_id": slippage_config_id
                    }
                }
            }
        )
    except ValueError as e:
        logger.warning(f"Invalid slippage config: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "success": False,
                "error": {
                    "code": "INVALID_CONFIG",
                    "message": str(e),
                    "details": {
                        "min_amount": request.min_amount,
                        "max_amount": request.max_amount
                    }
                }
            }
        )


@router.delete(
    "/{slippage_config_id}",
    response_model=SuccessResponse[SlippageConfigResponse],
    status_code=status.HTTP_200_OK,
    summary="删除滑点配置",
    description="管理员删除指定ID的滑点配置"
)
async def delete_slippage_config(
    slippage_config_id: int,
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin)
):
    """
    删除滑点配置端点（管理员专属）
    
    Args:
        slippage_config_id: 滑点配置ID
        session: 数据库会话
        current_admin: 当前认证管理员
    
    Returns:
        SuccessResponse[SlippageConfigResponse]: 删除的滑点配置
    
    Raises:
        HTTPException:
            - 401: 未认证
            - 403: 无管理员权限
            - 404: 滑点配置不存在
    """
    logger.info(
        f"Admin deleting slippage config: id={slippage_config_id}, admin_id={current_admin.id}"
    )
    
    try:
        # 删除滑点配置
        slippage_config = await slippage_service.delete_slippage_config(
            db=session,
            slippage_config_id=slippage_config_id
        )
        
        # 转换为响应模型
        response = SlippageConfigResponse.model_validate(slippage_config)
        return SuccessResponse(data=response)
        
    except SlippageConfigNotFoundError as e:
        logger.warning(f"Slippage config not found: {e}")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "success": False,
                "error": {
                    "code": "CONFIG_NOT_FOUND",
                    "message": str(e),
                    "details": {
                        "slippage_config_id": slippage_config_id
                    }
                }
            }
        )
