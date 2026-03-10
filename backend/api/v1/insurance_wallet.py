from decimal import Decimal, ROUND_DOWN
from datetime import datetime, timezone, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_db, get_current_user, get_redis_client
from models.user import User
from models.user_insurance_wallet import UserInsuranceWallet
from models.user_insurance_wallet_log import UserInsuranceWalletLog
from schemas.response import SuccessResponse, ErrorCode
from services.balance_service import BalanceService
from utils.constants import Constants
from services.insurance_wallet_service import InsuranceWalletService
from redis_client import RedisClient
from models.insurance_pool import InsurancePool
from models.insurance_pool_log import InsurancePoolLog


router = APIRouter(prefix="/insurance-wallet", tags=["保险钱包"])


@router.get(
    "",
    summary="获取保险钱包信息",
    description="获取用户的保险钱包余额以及各项保险开关（AI预测保险、事件合约保险）的状态。",
    response_model=SuccessResponse[dict],
    status_code=status.HTTP_200_OK,
)
async def get_wallet(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    try:
        result = await session.execute(
            select(UserInsuranceWallet).where(UserInsuranceWallet.user_id == current_user.id)
        )
        wallet = result.scalar_one_or_none()
        if wallet is None:
            wallet = UserInsuranceWallet(user_id=current_user.id, balance=Decimal("0"), switch=0, event_switch=0)

        return SuccessResponse(data={
            "user_id": wallet.user_id,
            "balance": str(wallet.balance),
            "locked_balance": str(wallet.locked_balance),
            "switch": bool(wallet.switch),
            "event_switch": bool(wallet.event_switch),
        })
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.DATABASE_ERROR,
                    "message": "Failed to query insurance wallet",
                    "details": str(e),
                },
            },
        )


@router.post(
    "/switch",
    summary="设置保险开关",
    description="开启或关闭AI预测保险或事件合约保险。开启后，系统将自动为您的对应仓位提供保险保障。",
    response_model=SuccessResponse[dict],
    status_code=status.HTTP_200_OK,
)
async def set_wallet_switch(
    switch: bool | None = Query(None, description="AI预测保险开关: True->开启; False->关闭"),
    event_switch: bool | None = Query(None, description="事件合约保险开关: True->开启; False->关闭"),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):

    insurance_wallet_service = InsuranceWalletService()

    try:
        
        # 获取并锁定保险钱包记录
        wallet = await insurance_wallet_service.get_or_create_wallet(
            user_id=current_user.id,
            session=session,
            for_update=True,
        )

        if switch is not None:
            wallet.switch = int(switch)
        
        if event_switch is not None:
            wallet.event_switch = int(event_switch)

        await session.flush()
        await session.refresh(wallet)
        await session.commit()

        return SuccessResponse(data={
            "user_id": wallet.user_id,
            "switch": bool(wallet.switch),
            "event_switch": bool(wallet.event_switch),
        })
    except Exception as e:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.DATABASE_ERROR,
                    "message": "Failed to update insurance wallet switch",
                    "details": str(e),
                },
            },
        )


@router.get(
    "/logs",
    response_model=SuccessResponse[dict],
    status_code=status.HTTP_200_OK,
)
async def get_wallet_logs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    try:
        total = await session.scalar(
            select(func.count(UserInsuranceWalletLog.id)).where(UserInsuranceWalletLog.user_id == current_user.id)
        )
        result = await session.execute(
            select(UserInsuranceWalletLog)
            .where(UserInsuranceWalletLog.user_id == current_user.id)
            .order_by(UserInsuranceWalletLog.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        logs = result.scalars().all()

        items = [
            {
                "trade_type": log.trade_type,
                "trade_item": log.trade_item,
                "value": str(log.value.quantize(Decimal("0.000001"), rounding=ROUND_DOWN)),
                "title": log.title,
                "created_at": log.created_at,
            }
            for log in logs
        ]

        return SuccessResponse(data={
            "total": int(total or 0),
            "page": page,
            "page_size": page_size,
            "items": items,
        })
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.DATABASE_ERROR,
                    "message": "Failed to query insurance wallet logs",
                    "details": str(e),
                },
            },
        )


@router.post(
    "/transfer",
    response_model=SuccessResponse[dict],
    status_code=status.HTTP_200_OK,
)
async def transfer(
    direction: int = Query(..., ge=0, le=1, description="划转方向: 0->用户余额到保险钱包; 1->保险钱包到用户余额"),
    amount: Decimal = Query(..., gt=0, description="划转金额（TAKER）"),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    redis_client: RedisClient = Depends(get_redis_client),
):
    lock_key = f"lock:insurance_wallet_transfer:{current_user.id}:{direction}"
    try:
        acquired = await redis_client.acquire_lock(lock_key, ttl_seconds=30)
        if not acquired:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail={
                    "success": False,
                    "error": {
                        "code": ErrorCode.RATE_LIMIT_EXCEEDED,
                        "message": "Duplicate submission, please try again later",
                        "details": None,
                    },
                },
            )
        balance_service = BalanceService()
        insurance_wallet_service = InsuranceWalletService()
        token_symbol = Constants.PLATFORM_TOKEN_SYMBOL
        chain_id = 0

        # 获取并锁定保险钱包记录
        wallet = await insurance_wallet_service.get_or_create_wallet(
            user_id=current_user.id,
            session=session,
            for_update=True,
        )

        # 锁定并获取 TAKER 余额记录
        user_balance = await balance_service.get_or_create_balance(
            user_id=current_user.id,
            chain_id=chain_id,
            token_symbol=token_symbol,
            token_address=None,
            session=session,
            for_update=True,
        )

        if direction == 0:
            # 从用户余额划转到保险钱包（检查可用余额）
            available_balance = user_balance.balance - user_balance.frozen_balance
            if available_balance < amount:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={
                        "success": False,
                        "error": {
                            "code": ErrorCode.INSUFFICIENT_BALANCE,
                            "message": "Insufficient balance, unable to transfer to insurance wallet",
                            "details": {
                                "required": str(amount),
                                "symbol": token_symbol,
                                "available": str(available_balance),
                            },
                        },
                    },
                )

            # 扣减用户余额并记录余额日志
            await balance_service.deduct_user_balance(
                user_id=current_user.id,
                chain_id=chain_id,
                token_symbol=token_symbol,
                trade_item=Constants.TRADE_ITEM["TRANSFER"],
                title="Transfer to Insurance Wallet",
                amount=amount,
                source_id=current_user.id,
                session=session,
            )
            await session.refresh(user_balance)

            # 增加保险钱包余额并记录保险钱包日志（封装到服务）
            await insurance_wallet_service.add_balance(
                user_id=current_user.id,
                amount=amount,
                title="Transfer In",
                trade_item=Constants.TRADE_ITEM["TRANSFER"],
                source_id=current_user.id,
                session=session,
            )

        else:
            # 从保险钱包划转到用户余额（检查保险钱包余额）
            if wallet.balance < amount:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={
                        "success": False,
                        "error": {
                            "code": ErrorCode.INSUFFICIENT_BALANCE,
                            "message": "Insufficient insurance wallet balance, unable to transfer to user balance",
                            "details": {
                                "required": str(amount),
                                "symbol": token_symbol,
                                "available": str(wallet.balance),
                            },
                        },
                    },
                )

            # 减少保险钱包余额并记录保险钱包日志（封装到服务）
            try:
                await insurance_wallet_service.deduct_balance(
                    user_id=current_user.id,
                    amount=amount,
                    title="Transfer Out",
                    trade_item=Constants.TRADE_ITEM["TRANSFER"],
                    source_id=current_user.id,
                    session=session,
                )
            except ValueError:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={
                        "success": False,
                        "error": {
                            "code": ErrorCode.INSUFFICIENT_BALANCE,
                            "message": "Insufficient insurance wallet balance, unable to transfer to user balance",
                            "details": {
                                "required": str(amount),
                                "symbol": token_symbol,
                                "available": str(wallet.balance),
                            },
                        },
                    },
                )

            # 增加用户余额并记录余额日志
            await balance_service.add_user_balance(
                user_id=current_user.id,
                chain_id=chain_id,
                token_symbol=token_symbol,
                trade_item=Constants.TRADE_ITEM["TRANSFER"],
                title="Transfer from Insurance Wallet",
                amount=amount,
                source_id=current_user.id,
                session=session,
            )
            await session.refresh(user_balance)

        await session.commit()
        await redis_client.release_lock(lock_key)

        return SuccessResponse(data={
            "user_id": wallet.user_id,
            "user_balance": {
                "balance": str(user_balance.balance.quantize(Decimal("0.000001"), rounding=ROUND_DOWN)),
                "frozen_balance": str(user_balance.frozen_balance.quantize(Decimal("0.000001"), rounding=ROUND_DOWN)),
            },
            "insurance_wallet": {
                "balance": str(wallet.balance.quantize(Decimal("0.000001"), rounding=ROUND_DOWN)),
            },
        })
    except HTTPException as http_exc:
        await session.rollback()
        if getattr(http_exc, "status_code", None) != status.HTTP_429_TOO_MANY_REQUESTS:
            await redis_client.release_lock(lock_key)
        raise
    except Exception as e:
        await session.rollback()
        await redis_client.release_lock(lock_key)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.DATABASE_ERROR,
                    "message": "TAKER fund transfer failed",
                    "details": str(e),
                },
            },
        )

@router.get(
    "/pool",
    response_model=SuccessResponse[dict],
    status_code=status.HTTP_200_OK,
)
async def get_insurance_pool_amount(
    session: AsyncSession = Depends(get_db),
):
    try:
        total = await session.scalar(select(func.sum(InsurancePool.amount)))
        amount = total or Decimal("0")

        now = datetime.now(timezone.utc)
        start_of_yesterday = (now - timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        end_of_yesterday = start_of_yesterday + timedelta(days=1)

        yesterday_sum = await session.scalar(
            select(func.sum(InsurancePoolLog.value))
            .where(
                InsurancePoolLog.created_at >= start_of_yesterday,
                InsurancePoolLog.created_at < end_of_yesterday,
                InsurancePoolLog.trade_type == 0,
            )
        )
        yesterday_increase = yesterday_sum or Decimal("0")
        def fmt4(v: Decimal) -> str:
            s = 1 if v >= 0 else -1
            return str(((v.copy_abs().quantize(Decimal("0.001"), rounding=ROUND_DOWN) + Decimal("0.0005")) * s).quantize(Decimal("0.0001"), rounding=ROUND_DOWN))
        return SuccessResponse(data={
            "amount": fmt4(amount),
            "yesterdayIncrease": fmt4(yesterday_increase),
        })
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.DATABASE_ERROR,
                    "message": "Failed to query insurance pool",
                    "details": str(e),
                },
            },
        )
