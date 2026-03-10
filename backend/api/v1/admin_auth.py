"""
管理员认证相关的 API 端点

提供管理员登录、Token 刷新和获取当前管理员信息的接口
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from jose import JWTError

from api.deps import get_db, get_current_admin
from schemas.admin import (
    AdminNonceRequest,
    AdminNonceResponse,
    AdminLoginRequest,
    AdminLoginResponse,
    AdminInfo,
    AdminTokenRefreshResponse
)
from schemas.response import SuccessResponse, ErrorResponse, ErrorDetail, ErrorCode
from services.admin_auth_service import admin_auth_service
from models.admin import Admin
from config import settings


router = APIRouter(prefix="/admin/auth", tags=["管理员认证"])


@router.post(
    "/nonce",
    response_model=SuccessResponse[AdminNonceResponse],
    status_code=status.HTTP_200_OK,
    summary="获取管理员登录 Nonce",
    description="为管理员钱包地址生成用于签名的 nonce"
)
async def get_admin_nonce(
    request: AdminNonceRequest,
    session: AsyncSession = Depends(get_db)
):
    """
    获取管理员登录 Nonce 端点
    
    验证钱包地址是否为活跃管理员，如果是则生成新的 nonce
    
    Args:
        request: 包含钱包地址的请求
        session: 数据库会话
    
    Returns:
        SuccessResponse[AdminNonceResponse]: 包含 nonce 和签名消息的成功响应
    
    Raises:
        HTTPException: 
            - 401: 钱包地址不是活跃管理员
    """
    try:
        nonce = await admin_auth_service.generate_nonce(
            wallet_address=request.wallet_address,
            session=session
        )
        
        # 构造签名消息
        message = f"Sign this message to authenticate: {nonce}"
        
        nonce_response = AdminNonceResponse(
            nonce=nonce,
            message=message
        )
        
        return SuccessResponse(data=nonce_response)
        
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "success": False,
                "error": {
                    "code": "ADMIN_NOT_FOUND",
                    "message": str(e),
                    "details": None
                }
            }
        )



@router.post(
    "/login",
    response_model=SuccessResponse[AdminLoginResponse],
    status_code=status.HTTP_200_OK,
    summary="管理员登录",
    description="通过钱包签名验证进行管理员登录"
)
async def admin_login(
    request: AdminLoginRequest,
    session: AsyncSession = Depends(get_db)
):
    """
    管理员登录端点
    
    验证钱包签名，如果签名有效且钱包地址是活跃管理员，返回 JWT Token
    
    Args:
        request: 登录请求，包含钱包地址、签名和消息
        session: 数据库会话
    
    Returns:
        SuccessResponse[AdminLoginResponse]: 包含 Token 和管理员信息的成功响应
    
    Raises:
        HTTPException: 
            - 401: 签名验证失败、钱包不是管理员或管理员已被禁用
    """
    try:
        # 执行登录
        access_token = await admin_auth_service.admin_login(
            wallet_address=request.wallet_address,
            signature=request.signature,
            message=request.message,
            session=session
        )
        
        # 获取管理员信息
        admin = await admin_auth_service.get_admin_by_wallet(
            wallet_address=request.wallet_address,
            session=session
        )
        
        # 构造响应
        expires_in = settings.JWT_ACCESS_TOKEN_EXPIRE_HOURS * 3600  # 转换为秒
        
        login_response = AdminLoginResponse(
            access_token=access_token,
            token_type="bearer",
            expires_in=expires_in,
            admin=AdminInfo.model_validate(admin)
        )
        
        return SuccessResponse(data=login_response)
        
    except ValueError as e:
        error_message = str(e)
        
        # 根据错误消息确定错误代码
        if "not an active admin" in error_message:
            error_code = "ADMIN_NOT_FOUND"
        elif "Signature verification failed" in error_message:
            error_code = "INVALID_SIGNATURE"
        elif "Nonce is invalid" in error_message:
            error_code = "INVALID_NONCE"
        else:
            error_code = "ADMIN_INACTIVE"
        
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "success": False,
                "error": {
                    "code": error_code,
                    "message": error_message,
                    "details": None
                }
            }
        )


@router.get(
    "/me",
    response_model=SuccessResponse[AdminInfo],
    status_code=status.HTTP_200_OK,
    summary="获取当前管理员信息",
    description="获取当前认证管理员的详细信息"
)
async def get_current_admin_info(
    current_admin: Admin = Depends(get_current_admin)
):
    """
    获取当前管理员信息端点
    
    返回当前认证管理员的详细信息
    
    Args:
        current_admin: 当前认证管理员（从依赖注入获取）
    
    Returns:
        SuccessResponse[AdminInfo]: 包含管理员信息的成功响应
    
    Raises:
        HTTPException:
            - 401: Token 无效或管理员不存在
            - 403: Token 有效但没有管理员角色
    """
    admin_info = AdminInfo.model_validate(current_admin)
    return SuccessResponse(data=admin_info)


@router.post(
    "/refresh",
    response_model=SuccessResponse[AdminTokenRefreshResponse],
    status_code=status.HTTP_200_OK,
    summary="刷新管理员 Token",
    description="使用当前 Token 刷新获取新的管理员 Token"
)
async def refresh_admin_token(
    current_admin: Admin = Depends(get_current_admin)
):
    """
    刷新管理员 Token 端点
    
    验证当前 Token 的有效性，如果有效则生成新 Token
    
    Args:
        current_admin: 当前认证管理员（从依赖注入获取）
    
    Returns:
        SuccessResponse[AdminTokenRefreshResponse]: 包含新 Token 的成功响应
    
    Raises:
        HTTPException:
            - 401: Token 无效或已过期
            - 403: Token 有效但没有管理员角色
    """
    try:
        # 创建新 Token
        new_token = admin_auth_service._create_admin_token(
            admin_id=current_admin.id,
            wallet_address=current_admin.wallet_address
        )
        
        expires_in = settings.JWT_ACCESS_TOKEN_EXPIRE_HOURS * 3600  # 转换为秒
        
        token_response = AdminTokenRefreshResponse(
            access_token=new_token,
            token_type="bearer",
            expires_in=expires_in
        )
        
        return SuccessResponse(data=token_response)
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.INTERNAL_ERROR,
                    "message": "Token refresh failed",
                    "details": None
                }
            }
        )
