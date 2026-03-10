"""
持仓相关的 API 端点

提供持仓创建、查询和管理的接口
"""
import asyncio
import logging
from typing import Optional
from decimal import Decimal
from sqlalchemy import select
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from models.user_insurance_wallet import UserInsuranceWallet
from services.insurance_wallet_service import InsuranceWalletService
from services.data_dictionary_service import DataDictionaryService
from services.balance_service import BalanceService
from utils.constants import Constants
from api.deps import get_db, get_current_user
from models.user import User
from schemas.position import (
    CreatePositionRequest,
    PositionResponse,
    PositionListResponse
)
from schemas.response import SuccessResponse, ErrorCode
from services.position_service import (
    PositionService,
    InsufficientBalanceError,
    InvalidTimeframeError,
    InvalidSymbolError,
    PositionNotFoundError,
    MarketNotOpenError,
    OPEN_POSITION_TIMEFRAMES
)
from tasks.settlement_tasks import schedule_settlement_task
from config import settings

# 配置日志
logger = logging.getLogger(__name__)

router = APIRouter(prefix="/positions", tags=["持仓"])

@router.post(
    "",
    response_model=SuccessResponse[PositionResponse],
    status_code=status.HTTP_201_CREATED,
    summary="创建持仓",
    description="创建新的合约持仓，系统将自动获取当前市场价格并冻结用户余额"
)
async def create_position(
    request: CreatePositionRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    创建持仓端点
    
    业务流程：
    1. 验证用户身份（JWT 认证）
    2. 验证请求参数（交易对、方向、金额、时间周期）
    3. 从币安 API 获取当前市场价格
    4. 验证用户余额是否充足
    5. 冻结用户余额
    6. 创建持仓记录
    7. 调度延迟结算任务
    
    Args:
        request: 创建持仓请求
        current_user: 当前认证用户
        db: 数据库会话
    
    Returns:
        SuccessResponse[PositionResponse]: 包含持仓信息的成功响应
    
    Raises:
        HTTPException:
            - 400: 参数验证失败（余额不足、无效的交易对、无效的时间周期等）
            - 401: 未授权访问
            - 503: 外部服务不可用（币安 API）
            - 500: 服务器内部错误
    """
    logger.info(
        f"Create position request: user_id={current_user.id}, "
        f"symbol={request.symbol}, direction={request.direction}, "
        f"amount={request.amount}, token_symbol={request.token_symbol}, "
        f"timeframe={request.timeframe}, type={request.type}, "
        f"ai_prediction_ref={request.ai_prediction_ref}"
    )

    if not settings.OPEN_POSITION_API_ENABLED:
        logger.warning(
            "Open position API is temporarily disabled by configuration: "
            f"user_id={current_user.id}, symbol={request.symbol}, direction={request.direction}, "
            f"amount={request.amount}, token_symbol={request.token_symbol}, "
            f"timeframe={request.timeframe}, type={request.type}, "
            f"ai_prediction_ref={request.ai_prediction_ref}"
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.POSITION_API_UNAVAILABLE,
                    "message": "Open position API is temporarily unavailable",
                    "details": {
                        "reason": "disabled_by_configuration",
                        "config_key": "OPEN_POSITION_API_ENABLED"
                    }
                }
            }
        )
    
    position_service = PositionService()
    data_dictionary_service = DataDictionaryService()
    insurance_wallet_service = InsuranceWalletService()
    balance_service = BalanceService()
    
    try:
        # 事件合约保险前置判定：在开仓前读取“下单时可用余额”并计算10%阈值
        event_insurance_precheck_switch = None
        event_precheck_balance_10_percent = None
        event_precheck_available_balance = None
        if request.type == 0:
            pre_order_balance = await balance_service.get_or_create_balance(
                user_id=current_user.id,
                chain_id=0,
                token_symbol=request.token_symbol,
                token_address=None,
                session=db,
                for_update=True,
            )
            event_precheck_available_balance = pre_order_balance.balance - pre_order_balance.frozen_balance
            event_precheck_balance_10_percent = event_precheck_available_balance * Decimal("0.1")
            event_insurance_precheck_switch = 1 if request.amount <= event_precheck_balance_10_percent else 0

            logger.info(
                f"[EVENT_INSURANCE_PRECHECK_BEFORE_OPEN] user_id={current_user.id}, "
                f"token_symbol={request.token_symbol}, request_amount={request.amount}, "
                f"available_balance_before_order={event_precheck_available_balance}, "
                f"balance_10_percent={event_precheck_balance_10_percent}, "
                f"precheck_switch={event_insurance_precheck_switch}"
            )

        # 创建持仓
        position = await position_service.create_position(
            db=db,
            user_id=current_user.id,
            symbol=request.symbol,
            direction=request.direction,
            amount=request.amount,
            token_symbol=request.token_symbol,
            timeframe=request.timeframe,
            type=request.type,
            ai_prediction_ref=request.ai_prediction_ref
        )

        # 仓位保险自动扣费逻辑
        # type=0: 普通/事件合约仓位，使用 event_switch 和 EVENT_INSURANCE_RATE
        # type=1: AI预测仓位，使用 switch 和 INSURANCE_RATE
        if request.type in (0, 1):
            # 查询用户保险钱包状态
            result = await db.execute(
                select(UserInsuranceWallet).where(UserInsuranceWallet.user_id == current_user.id)
            )
            wallet = result.scalar_one_or_none()
            
            # 根据类型确定对应的开关和费率配置名称
            if request.type == 1:
                insurance_switch = wallet.switch if wallet else 0
                rate_name = "INSURANCE_RATE"
                insurance_type_label = "AI"
            else:  # type == 0
                insurance_switch = wallet.event_switch if wallet else 0
                rate_name = "EVENT_INSURANCE_RATE"
                insurance_type_label = "Event"

                # 先使用“下单前10%判定”决定 insurance_switch，不通过则直接置0
                if event_insurance_precheck_switch == 0:
                    insurance_switch = 0
                    logger.info(
                        f"[EVENT_INSURANCE_PRECHECK_SKIP_PREMIUM] "
                        f"position amount exceeds 10% threshold before order, skip premium deduction: "
                        f"user_id={current_user.id}, position_id={position.id}, "
                        f"position_amount={position.amount}, "
                        f"available_balance_before_order={event_precheck_available_balance}, "
                        f"balance_10_percent={event_precheck_balance_10_percent}"
                    )

            # 如果对应的保险开关已开启
            if wallet is not None and insurance_switch == 1:
                # 从数据字典获取费率，默认 0.05
                insurance_rate = await data_dictionary_service.get_data_dictionary_value(
                    session=db,
                    name=rate_name,
                    default=Decimal("0.05"),
                )

                # 计算保费
                insurance_fee = position.amount * insurance_rate
                
                # 余额充足则执行扣费
                if wallet.balance >= insurance_fee:
                    await insurance_wallet_service.deduct_balance(
                        user_id=current_user.id,
                        amount=insurance_fee,
                        title=f"Insurance premium deduction ({insurance_type_label})",
                        trade_item=Constants.TRADE_ITEM["INSURANCE_EXPENSE"],
                        source_id=position.id,
                        session=db
                    )
        
        # 提交事务
        await db.commit()
        await db.refresh(position)
        
        logger.info(f"Position created successfully: id={position.id}")
        
        # 调度 Celery 延迟结算任务（使用 asyncio.to_thread + create_task）
        # 在后台线程池中执行 Redis 连接，完全不阻塞 API 响应
        # 即使 Redis 连接慢也不会影响其他请求
        asyncio.create_task(
            asyncio.to_thread(
                schedule_settlement_task.delay,
                position_id=position.id,
                settlement_time_str=position.settlement_time.isoformat(),
                symbol=position.symbol
            )
        )
        
        # 构造响应
        response_data = await PositionResponse.from_position(position, db)
        
        return SuccessResponse(data=response_data)
    
    except MarketNotOpenError as e:
        logger.warning(f"Market not open: {e}")
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.MARKET_NOT_OPEN,
                    "message": "Current market is not open",
                    "details": {"error": str(e)}
                }
            }
        )
    
    except InsufficientBalanceError as e:
        logger.warning(f"Insufficient balance: {e}")
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.INSUFFICIENT_BALANCE,
                    "message": "Insufficient available balance",
                    "details": {"error": str(e)}
                }
            }
        )
    
    except InvalidSymbolError as e:
        logger.warning(f"Invalid symbol: {e}")
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.INVALID_SYMBOL,
                    "message": "Invalid trading pair symbol",
                    "details": {"error": str(e)}
                }
            }
        )
    
    except InvalidTimeframeError as e:
        logger.warning(f"Invalid timeframe: {e}")
        await db.rollback()
        error_message = str(e)
        is_not_opened = error_message == "Not open yet"
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.INVALID_TIMEFRAME,
                    "message": "Not open yet" if is_not_opened else "Invalid time interval",
                    "details": {
                        "error": error_message,
                        "supported_timeframes": sorted(list(OPEN_POSITION_TIMEFRAMES)),
                        "unsupported_timeframes": ["4h", "1d", "1w"]
                    }
                }
            }
        )
    
    except ValueError as e:
        logger.warning(f"Validation error: {e}")
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.INVALID_AMOUNT,
                    "message": "Parameter validation failed",
                    "details": {"error": str(e)}
                }
            }
        )
    
    except Exception as e:
        logger.error(f"Failed to create position: {e}", exc_info=True)
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.INTERNAL_ERROR,
                    "message": "Failed to create position",
                    "details": None
                }
            }
        )


@router.get(
    "",
    response_model=SuccessResponse[PositionListResponse],
    status_code=status.HTTP_200_OK,
    summary="获取持仓列表",
    description="获取当前用户的持仓列表，支持按状态和类型筛选"
)
async def get_positions(
    status_filter: Optional[str] = Query(
        None,
        alias="status",
        description="持仓状态筛选（ACTIVE, PENDING_SETTLEMENT, SETTLED）",
        pattern="^(ACTIVE|PENDING_SETTLEMENT|SETTLED)$"
    ),
    position_type: int = Query(
        default=0,
        alias="type",
        ge=0,
        le=1,
        description="仓位类型筛选（0=普通/事件合约仓位, 1=AI预测仓位）"
    ),
    page: int = Query(
        default=1,
        ge=1,
        description="页码（从1开始）"
    ),
    limit: int = Query(
        default=20,
        ge=1,
        le=100,
        description="每页数量（1-100）"
    ),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    获取持仓列表端点
    
    返回当前用户的所有持仓记录，支持按状态筛选
    
    Args:
        status_filter: 持仓状态筛选（可选）
        current_user: 当前认证用户
        db: 数据库会话
    
    Returns:
        SuccessResponse[PositionListResponse]: 包含持仓列表的成功响应
    
    Raises:
        HTTPException:
            - 401: 未授权访问
            - 500: 服务器内部错误
    """
    logger.info(
        f"Get positions request: user_id={current_user.id}, "
        f"status_filter={status_filter}, type={position_type}, "
        f"page={page}, limit={limit}"
    )
    
    position_service = PositionService()
    
    try:
        # 获取持仓列表
        positions, total = await position_service.get_user_positions_paginated(
            db=db,
            user_id=current_user.id,
            page=page,
            limit=limit,
            status=status_filter,
            type=position_type
        )
        
        logger.info(
            f"Found paginated positions for user {current_user.id}: "
            f"returned={len(positions)}, total={total}, page={page}, limit={limit}"
        )
        
        # 构造响应
        response_data = await PositionListResponse.from_positions(
            positions=positions,
            db=db,
            total=total,
            page=page,
            limit=limit
        )
        
        return SuccessResponse(data=response_data)
    
    except Exception as e:
        logger.error(f"Failed to get positions: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.INTERNAL_ERROR,
                    "message": "Failed to retrieve position list",
                    "details": None
                }
            }
        )


@router.get(
    "/{position_id}",
    response_model=SuccessResponse[PositionResponse],
    status_code=status.HTTP_200_OK,
    summary="获取持仓详情",
    description="获取指定持仓的详细信息"
)
async def get_position(
    position_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    获取持仓详情端点
    
    返回指定持仓的详细信息，包括开仓价格、平仓价格、盈亏等
    
    Args:
        position_id: 持仓 ID
        current_user: 当前认证用户
        db: 数据库会话
    
    Returns:
        SuccessResponse[PositionResponse]: 包含持仓详情的成功响应
    
    Raises:
        HTTPException:
            - 401: 未授权访问
            - 404: 持仓不存在或无权访问
            - 500: 服务器内部错误
    """
    logger.info(
        f"Get position request: position_id={position_id}, "
        f"user_id={current_user.id}"
    )
    
    position_service = PositionService()
    
    try:
        # 获取持仓详情
        position = await position_service.get_position_by_id(
            db=db,
            position_id=position_id,
            user_id=current_user.id
        )
        
        logger.info(f"Position found: id={position.id}")
        
        # 构造响应
        response_data = await PositionResponse.from_position(position, db)
        
        return SuccessResponse(data=response_data)
    
    except PositionNotFoundError as e:
        logger.warning(f"Position not found: {e}")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.POSITION_NOT_FOUND,
                    "message": "Position not found or access denied",
                    "details": {"error": str(e)}
                }
            }
        )
    
    except Exception as e:
        logger.error(f"Failed to get position: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.INTERNAL_ERROR,
                    "message": "Failed to retrieve position details",
                    "details": None
                }
            }
        )


# 导出 SSE 管理器，供其他模块使用（市场价格流仍需要）
__all__ = ["router"]
