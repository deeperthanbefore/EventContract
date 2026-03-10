"""
认证相关的 API 端点

提供用户登录、Token 刷新和获取当前用户信息的接口
"""
import logging
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_db, get_current_user, get_redis_client

logger = logging.getLogger(__name__)
from schemas.auth import (
    LoginRequest,
    LoginResponse,
    NonceRequest,
    NonceResponse,
    TokenResponse,
    UserInfo,
)
from schemas.response import SuccessResponse, ErrorResponse, ErrorDetail, ErrorCode
from services.auth_service import AuthService
from models.user import User
from models.user_power_wallet import UserPowerWallet
from models.user_balance_log import UserBalanceLog
from models.user_balance import UserBalance
from utils.constants import Constants
from config import settings
from redis_client import RedisClient
from services.registration_abuse_service import RegistrationAbuseService


router = APIRouter(prefix="/auth", tags=["认证"])


@router.post(
    "/nonce",
    response_model=SuccessResponse[NonceResponse],
    status_code=status.HTTP_200_OK,
    summary="获取登录 Nonce",
    description="为用户钱包地址生成一次性登录 challenge（防重放）"
)
async def get_login_nonce(
    request: NonceRequest,
    session: AsyncSession = Depends(get_db)
):
    """
    获取用户登录 challenge。
    """
    auth_service = AuthService()
    logger.info("[AUTH_NONCE] 收到 nonce 请求: wallet=%s", request.wallet_address)

    challenge = await auth_service.issue_login_challenge(
        wallet_address=request.wallet_address,
        session=session
    )
    logger.info(
        "[AUTH_NONCE] challenge 签发成功: wallet=%s, challenge_id=%s, expires_at=%s",
        request.wallet_address,
        challenge.id,
        challenge.expires_at.isoformat(),
    )
    return SuccessResponse(
        data=NonceResponse(
            nonce=challenge.nonce,
            message=challenge.message,
            expires_at=challenge.expires_at,
        )
    )


@router.post(
    "/login",
    response_model=SuccessResponse[LoginResponse],
    status_code=status.HTTP_200_OK,
    summary="钱包登录/注册",
    description="通过钱包签名验证进行登录，如果用户不存在则自动注册"
)
async def login(
    http_request: Request,
    request: LoginRequest,
    session: AsyncSession = Depends(get_db),
    redis_client: RedisClient = Depends(get_redis_client),
):
    """
    钱包登录/注册端点
    
    验证钱包签名，如果签名有效：
    - 用户已存在：返回用户信息和 JWT Token
    - 用户不存在：创建新用户并返回信息和 JWT Token

    Args:
        request: 登录请求，包含钱包地址、签名、消息和可选的邀请人ID
        session: 数据库会话
    
    Returns:
        SuccessResponse[LoginResponse]: 包含 Token 和用户信息的成功响应
    
    Raises:
        HTTPException: 
            - 401: 签名验证失败
            - 500: 服务器内部错误
    """
    logger.info(f"[LOGIN] 收到登录请求: wallet_address={request.wallet_address}")
    
    auth_service = AuthService()

    # 校验 challenge
    try:
        challenge = await auth_service.validate_login_challenge(
            wallet_address=request.wallet_address,
            message=request.message,
            session=session,
        )
    except ValueError as e:
        logger.warning(
            "[LOGIN] challenge 校验失败: wallet_address=%s, reason=%s",
            request.wallet_address,
            str(e),
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.INVALID_NONCE,
                    "message": str(e),
                    "details": None
                }
            }
        )

    # 验证签名
    logger.info(f"[LOGIN] 开始验证签名...")
    try:
        is_valid = auth_service.verify_signature(
            wallet_address=request.wallet_address,
            message=request.message,
            signature=request.signature
        )
        logger.info(f"[LOGIN] 签名验证结果: {is_valid}")
    except Exception as e:
        logger.error(f"[LOGIN] 签名验证异常: {type(e).__name__}: {e}", exc_info=True)
        is_valid = False
    
    if not is_valid:
        logger.warning(f"[LOGIN] 签名验证失败: wallet_address={request.wallet_address}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.INVALID_SIGNATURE,
                    "message": "Signature verification failed",
                    "details": None
                }
            }
        )

    # 原子消费 challenge，确保一次性
    consumed = await auth_service.consume_login_challenge(
        challenge_id=challenge.id,
        session=session,
    )
    if not consumed:
        logger.warning(
            "[LOGIN] challenge 消费失败: wallet_address=%s, challenge_id=%s",
            request.wallet_address,
            challenge.id,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.INVALID_NONCE,
                    "message": "Login challenge is invalid or expired",
                    "details": None
                }
            }
        )

    try:
        # 登录或注册用户
        reg_abuse_service = RegistrationAbuseService()
        client_ip = reg_abuse_service.get_client_ip(http_request)
        existing_user = await auth_service.user_service.get_user_by_wallet(
            request.wallet_address,
            session,
        )
        is_registering_new_user = existing_user is None
        logger.info(
            "[LOGIN] 注册风控预检查: wallet=%s, client_ip=%s, is_new=%s",
            request.wallet_address,
            client_ip,
            is_registering_new_user,
        )
        if is_registering_new_user:
            blocked, ttl_seconds = await reg_abuse_service.is_blocked(
                redis_client=redis_client,
                client_ip=client_ip,
            )
            if blocked:
                logger.warning(
                    "[LOGIN] 注册请求被 IP 封禁拦截: wallet=%s, ip=%s, ttl_seconds=%s",
                    request.wallet_address,
                    client_ip,
                    ttl_seconds,
                )
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail={
                        "success": False,
                        "error": {
                            "code": ErrorCode.REGISTRATION_IP_BLOCKED,
                            "message": "Registration temporarily blocked for this IP",
                            "details": {
                                "client_ip": client_ip,
                                "retry_after_seconds": ttl_seconds,
                            },
                        }
                    },
                )

        logger.info(f"[LOGIN] 签名验证通过，开始登录或注册用户...")
        user, is_new_user = await auth_service.login_or_register_with_status(
            wallet_address=request.wallet_address,
            referrer_code=request.referrer_code,
            session=session
        )
        logger.info(f"[LOGIN] 用户登录/注册成功: user_id={user.id}, wallet={user.wallet_address}")

        if is_new_user:
            current_count, blocked_now = await reg_abuse_service.record_successful_registration(
                redis_client=redis_client,
                client_ip=client_ip,
            )
            logger.info(
                "[LOGIN] 注册IP计数完成: wallet=%s, ip=%s, current_count=%s, blocked_now=%s",
                request.wallet_address,
                client_ip,
                current_count,
                blocked_now,
            )
        
        # 创建 JWT Token
        logger.info(f"[LOGIN] 开始创建 JWT Token...")
        access_token = auth_service.create_access_token(
            user_id=user.id,
            wallet_address=user.wallet_address
        )
        logger.info(f"[LOGIN] JWT Token 创建成功")
        
        # 构造响应
        expires_in = settings.JWT_ACCESS_TOKEN_EXPIRE_HOURS * 3600  # 转换为秒
        
        login_response = LoginResponse(
            access_token=access_token,
            token_type="bearer",
            expires_in=expires_in,
            user=UserInfo.model_validate(user)
        )
        
        logger.info(f"[LOGIN] 登录流程完成，返回响应")
        return SuccessResponse(data=login_response)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[LOGIN] 登录失败: {type(e).__name__}: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.DATABASE_ERROR,
                    "message": "Login failed",
                    "details": None
                }
            }
        )


@router.post(
    "/refresh",
    response_model=SuccessResponse[TokenResponse],
    status_code=status.HTTP_200_OK,
    summary="刷新 Token",
    description="使用当前 Token 刷新获取新的 Token"
)
async def refresh_token(
    current_user: User = Depends(get_current_user)
):
    """
    刷新 Token 端点
    
    验证当前 Token 的有效性，如果在刷新窗口期内则生成新 Token
    
    Args:
        current_user: 当前认证用户（从依赖注入获取）
    
    Returns:
        SuccessResponse[TokenResponse]: 包含新 Token 的成功响应
    
    Raises:
        HTTPException:
            - 401: Token 无效或已过期超过刷新窗口期
            - 500: 服务器内部错误
    """
    auth_service = AuthService()
    
    try:
        # 创建新 Token
        new_token = auth_service.create_access_token(
            user_id=current_user.id,
            wallet_address=current_user.wallet_address
        )
        
        expires_in = settings.JWT_ACCESS_TOKEN_EXPIRE_HOURS * 3600  # 转换为秒
        
        token_response = TokenResponse(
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


@router.get(
    "/me",
    response_model=SuccessResponse[UserInfo],
    status_code=status.HTTP_200_OK,
    summary="获取当前用户信息",
    description="获取当前认证用户的详细信息"
)
async def get_current_user_info(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    """
    获取当前用户信息端点
    
    返回当前认证用户的详细信息
    
    Args:
        current_user: 当前认证用户（从依赖注入获取）
    
    Returns:
        SuccessResponse[UserInfo]: 包含用户信息的成功响应
    
    Raises:
        HTTPException:
            - 401: Token 无效或用户不存在
    """
    power_value = Decimal("0")
    power_level = 0
    acceleration_quota = Decimal("0")

    result_power = await session.execute(
        select(UserPowerWallet.value, UserPowerWallet.level, UserPowerWallet.acceleration_quota).where(
            UserPowerWallet.user_id == current_user.id
        )
    )
    row_power = result_power.one_or_none()
    if row_power is not None:
        power_value = row_power[0] or Decimal("0")
        power_level = row_power[1] or 0
        acceleration_quota = row_power[2] or Decimal("0")

    total_output_decimal = await session.scalar(
        select(func.coalesce(func.sum(UserBalanceLog.value), 0)).where(
            UserBalanceLog.user_id == current_user.id,
            UserBalanceLog.token_symbol == Constants.PLATFORM_TOKEN_SYMBOL,
            UserBalanceLog.trade_type == 0,
            UserBalanceLog.trade_item == 4,
        )
    )
    if total_output_decimal is None:
        total_output_decimal = Decimal("0")

    now = datetime.now(timezone.utc)
    start_of_day = datetime(now.year, now.month, now.day)
    end_of_day = start_of_day + timedelta(days=1)

    today_output_decimal = await session.scalar(
        select(func.coalesce(func.sum(UserBalanceLog.value), 0)).where(
            UserBalanceLog.user_id == current_user.id,
            UserBalanceLog.token_symbol == Constants.PLATFORM_TOKEN_SYMBOL,
            UserBalanceLog.trade_type == 0,
            UserBalanceLog.trade_item == 4,
            UserBalanceLog.created_at >= start_of_day,
            UserBalanceLog.created_at < end_of_day,
        )
    )
    if today_output_decimal is None:
        today_output_decimal = Decimal("0")

    release_frozen_balance = Decimal("0")
    result_balance = await session.execute(
        select(UserBalance.release_frozen_balance).where(
            UserBalance.user_id == current_user.id,
            UserBalance.chain_id == 0,
            UserBalance.token_symbol == Constants.PLATFORM_TOKEN_SYMBOL,
            UserBalance.token_address.is_(None),
        )
    )
    row_balance = result_balance.one_or_none()
    if row_balance is not None:
        release_frozen_balance = row_balance[0] or Decimal("0")

    user_info = UserInfo.model_validate(
        {
            "id": current_user.id,
            "wallet_address": current_user.wallet_address,
            "user_level": current_user.user_level,
            "referrer_id": current_user.referrer_id,
            "referrer_code": current_user.referrer_code,
            "created_at": current_user.created_at,
            "updated_at": current_user.updated_at,
            "power_value": str(power_value),
            "power_level": power_level,
            "acceleration_quota": str(acceleration_quota),
            "total_output": str(total_output_decimal),
            "today_output": str(today_output_decimal),
            "release_frozen_balance": str(release_frozen_balance),
        }
    )
    return SuccessResponse(data=user_info)
