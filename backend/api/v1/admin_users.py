from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from api.deps import get_db, get_current_admin
from models.admin import Admin
from models.user import User
from models.external_user import ExternalUser
from models.user_balance import UserBalance
from models.user_insurance_wallet import UserInsuranceWallet
from models.user_insurance_wallet_log import UserInsuranceWalletLog
from schemas.response import SuccessResponse, ErrorCode
from schemas.admin_user import (
    AdminUserItem,
    AdminUserListResponse,
    AdminUserBalanceItem,
    AdminUserBalanceListResponse,
    AdminUserInsuranceLogItem,
    AdminUserInsuranceLogListResponse,
    AdminUserBalanceAdjustmentRequest,
    AdminUserDepositRequest,
)
from services.balance_service import BalanceService
from models.user_balance_log import UserBalanceLog
from utils.constants import Constants


router = APIRouter(prefix="/admin/users", tags=["管理员-用户管理"])


@router.get(
    "",
    response_model=SuccessResponse[AdminUserListResponse],
    status_code=status.HTTP_200_OK,
    summary="获取用户列表",
)
async def get_users(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    wallet_address: Optional[str] = Query(default=None, description="钱包地址模糊查询"),
    unilive_id: Optional[str] = Query(default=None, description="unilive_id查询"),
    referrer_wallet_address: Optional[str] = Query(default=None, description="推荐人钱包模糊查询"),
    user_level_type: Optional[int] = Query(default=None, description="等级类型筛选 0->自动; 1->手动"),
    insurance_switch: Optional[int] = Query(default=None, description="保险开关筛选 0->关闭; 1->开启"),
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    try:
        Referrer = aliased(User)

        # 基础查询（用于 total 统计）
        base = (
            select(func.count(func.distinct(User.id)))
            .join(Referrer, Referrer.id == User.referrer_id, isouter=True)
            .join(UserInsuranceWallet, UserInsuranceWallet.user_id == User.id, isouter=True)
            .join(ExternalUser, ExternalUser.wallet_address == User.wallet_address, isouter=True)
        )

        # 条件构建
        if wallet_address:
            wa = wallet_address.strip().lower()
            base = base.where(func.lower(User.wallet_address).like(f"%{wa}%"))
        if unilive_id and unilive_id.strip():
            uid = unilive_id.strip()
            base = base.where(ExternalUser.uno == uid)
        if referrer_wallet_address:
            rwa = referrer_wallet_address.strip().lower()
            base = base.where(func.lower(Referrer.wallet_address).like(f"%{rwa}%"))
        if user_level_type is not None:
            base = base.where(User.user_level_type == user_level_type)
        if insurance_switch is not None:
            base = base.where(func.coalesce(UserInsuranceWallet.switch, 0) == insurance_switch)

        total_scalar = await session.execute(base)
        total = total_scalar.scalar() or 0

        # 列表查询
        stmt = (
            select(
                User,
                Referrer.wallet_address,
                UserInsuranceWallet.balance,
                UserInsuranceWallet.switch,
                ExternalUser.uno,
            )
            .join(Referrer, Referrer.id == User.referrer_id, isouter=True)
            .join(UserInsuranceWallet, UserInsuranceWallet.user_id == User.id, isouter=True)
            .join(ExternalUser, ExternalUser.wallet_address == User.wallet_address, isouter=True)
        )
        if wallet_address:
            wa = wallet_address.strip().lower()
            stmt = stmt.where(func.lower(User.wallet_address).like(f"%{wa}%"))
        if unilive_id and unilive_id.strip():
            uid = unilive_id.strip()
            stmt = stmt.where(ExternalUser.uno == uid)
        if referrer_wallet_address:
            rwa = referrer_wallet_address.strip().lower()
            stmt = stmt.where(func.lower(Referrer.wallet_address).like(f"%{rwa}%"))
        if user_level_type is not None:
            stmt = stmt.where(User.user_level_type == user_level_type)
        if insurance_switch is not None:
            stmt = stmt.where(func.coalesce(UserInsuranceWallet.switch, 0) == insurance_switch)

        stmt = stmt.order_by(User.id.desc()).offset((page - 1) * limit).limit(limit)
        result = await session.execute(stmt)
        rows = result.all()

        def to_str_decimal(val: Optional[Decimal]) -> str:
            return str(val or Decimal("0"))

        items = [
            AdminUserItem(
                id=u.id,
                wallet_address=u.wallet_address,
                user_level=u.user_level,
                user_level_type=u.user_level_type,
                referrer_code=u.referrer_code,
                referrer_wallet_address=ref_wallet,
                insurance_balance=to_str_decimal(ins_balance),
                insurance_switch=bool(ins_switch or 0),
                created_at=u.created_at.isoformat(),
                unilive_id=uno,
            )
            for (u, ref_wallet, ins_balance, ins_switch, uno) in rows
        ]
        return SuccessResponse(
            data=AdminUserListResponse(items=items, total=int(total or 0), page=page, limit=limit)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.INTERNAL_ERROR,
                    "message": "Failed to retrieve user list",
                    "details": str(e),
                },
            },
        )


@router.post(
    "/{user_id}/balance-adjustment",
    response_model=SuccessResponse[None],
    status_code=status.HTTP_200_OK,
    summary="管理员调节用户余额",
)
async def adjust_user_balance(
    user_id: int,
    request: AdminUserBalanceAdjustmentRequest,
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    try:
        exists = await session.scalar(select(User.id).where(User.id == user_id))
        if not exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "success": False,
                    "error": {
                        "code": "USER_NOT_FOUND",
                        "message": "User not found",
                        "details": {"user_id": user_id},
                    },
                },
            )

        amount_decimal = Decimal(request.amount)
        if amount_decimal == 0:
            raise ValueError("变更金额不能为0")

        balance_service = BalanceService()
        
        # 确定 chain_id 和 token_address
        chain_id = 0

        if request.token_symbol == "TAKER":
            chain_id = 0
        elif request.token_symbol == "USDT":
            chain_id = 1
        else:
            raise ValueError(f"不支持的代币符号: {request.token_symbol}")

        # 1. 获取当前余额（用于日志记录前值）
        # 尝试查找现有的余额记录以确定 token_address (虽然这里已经根据 symbol 硬编码了，但为了健壮性，如果用户有其他链的资产...)
        # 但需求明确了 USDT -> 1, TAKER -> 0，所以不需要再去查现有的了，直接按规则来。
        # 如果数据库中存在 chain_id=1, symbol=USDT 但 address 不一样的记录（极小概率），这里 create_balance 也会处理（如果 user_id, chain_id, symbol, address 都匹配才会返回现有，否则创建新的）。
        # 这里逻辑简化为：直接使用确定的 chain_id 和 token_address 获取或创建余额。
        
        balance = await balance_service.get_or_create_balance(
            user_id=user_id,
            chain_id=chain_id,
            token_symbol=request.token_symbol,
            token_address=None,
            session=session,
            for_update=True
        )
        before_balance = balance.balance

        # 2. 更新余额
        balance.balance += amount_decimal
        if balance.balance < 0:
            raise ValueError(f"余额不足，当前余额: {before_balance}")
        
        await session.flush()
        after_balance = balance.balance

        # 3. 记录日志
        trade_type = Constants.TRADE_TYPE["INCOME"] if amount_decimal > 0 else Constants.TRADE_TYPE["EXPENSE"]
        trade_item = Constants.TRADE_ITEM["ADMIN_ADJUSTMENT"]
        
        balance_log = UserBalanceLog(
            user_id=user_id,
            chain_id=chain_id,
            token_symbol=request.token_symbol,
            trade_type=trade_type,
            trade_item=trade_item,
            value=abs(amount_decimal),
            before_balance=before_balance,
            after_balance=after_balance,
            title=f"Admin adjust balance",
            note=f"备注: {request.remark or ''}, 操作人: {current_admin.wallet_address}",
        )
        session.add(balance_log)
        await session.commit()

        return SuccessResponse(data=None)

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.PARAM_ERROR,
                    "message": str(e),
                },
            },
        )
    except Exception as e:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.INTERNAL_ERROR,
                    "message": "Failed to adjust user balance",
                    "details": str(e),
                },
            },
        )


@router.post(
    "/{user_id}/deposit",
    response_model=SuccessResponse[None],
    status_code=status.HTTP_200_OK,
    summary="管理员为用户充值",
)
async def deposit_user_balance(
    user_id: int,
    request: AdminUserDepositRequest,
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    try:
        exists = await session.scalar(select(User.id).where(User.id == user_id))
        if not exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "success": False,
                    "error": {
                        "code": "USER_NOT_FOUND",
                        "message": "User not found",
                        "details": {"user_id": user_id},
                    },
                },
            )

        amount_decimal = Decimal(request.amount)
        if amount_decimal <= 0:
            raise ValueError("充值金额必须为正数")

        balance_service = BalanceService()
        
        # 确定 chain_id
        chain_id = 0
        if request.token_symbol == "TAKER":
            chain_id = 0
        elif request.token_symbol == "USDT":
            chain_id = 1
        else:
            raise ValueError(f"不支持的代币符号: {request.token_symbol}")

        # 1. 获取/创建余额并锁定
        balance = await balance_service.get_or_create_balance(
            user_id=user_id,
            chain_id=chain_id,
            token_symbol=request.token_symbol,
            token_address=None,
            session=session,
            for_update=True
        )
        before_balance = balance.balance

        # 2. 更新余额
        balance.balance += amount_decimal
        await session.flush()
        after_balance = balance.balance

        # 3. 记录日志
        trade_type = Constants.TRADE_TYPE["INCOME"]
        trade_item = Constants.TRADE_ITEM["DEPOSIT"]
        
        balance_log = UserBalanceLog(
            user_id=user_id,
            chain_id=chain_id,
            token_symbol=request.token_symbol,
            trade_type=trade_type,
            trade_item=trade_item,
            value=amount_decimal,
            before_balance=before_balance,
            after_balance=after_balance,
            title="Recharge",
            note=f"Hash: {request.tx_hash}, 备注: {request.remark or ''}, 操作人: {current_admin.wallet_address}",
        )
        session.add(balance_log)
        await session.commit()

        return SuccessResponse(data=None)

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.PARAM_ERROR,
                    "message": str(e),
                },
            },
        )
    except Exception as e:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.INTERNAL_ERROR,
                    "message": "Failed to deposit user balance",
                    "details": str(e),
                },
            },
        )

@router.get(
    "/{user_id}/balances",
    response_model=SuccessResponse[AdminUserBalanceListResponse],
    status_code=status.HTTP_200_OK,
    summary="查询用户余额",
)
async def get_user_balances(
    user_id: int,
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    try:
        exists = await session.scalar(select(User.id).where(User.id == user_id))
        if not exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "success": False,
                    "error": {
                        "code": "USER_NOT_FOUND",
                        "message": "User not found",
                        "details": {"user_id": user_id},
                    },
                },
            )

        result = await session.execute(
            select(UserBalance).where(UserBalance.user_id == user_id).order_by(UserBalance.chain_id.asc())
        )
        balances = result.scalars().all()

        items = []
        for b in balances:
            available = (b.balance or Decimal("0")) - (b.frozen_balance or Decimal("0"))
            items.append(
                AdminUserBalanceItem(
                    chain_id=b.chain_id,
                    token_symbol=b.token_symbol,
                    token_address=b.token_address,
                    balance=str(b.balance or Decimal("0")),
                    frozen_balance=str(b.frozen_balance or Decimal("0")),
                    available_balance=str(available),
                )
            )

        return SuccessResponse(data=AdminUserBalanceListResponse(items=items))
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.INTERNAL_ERROR,
                    "message": "Failed to query user balance",
                    "details": str(e),
                },
            },
        )


@router.get(
    "/{user_id}/insurance-logs",
    response_model=SuccessResponse[AdminUserInsuranceLogListResponse],
    status_code=status.HTTP_200_OK,
    summary="查询用户保险钱包日志",
)
async def get_user_insurance_logs(
    user_id: int,
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    try:
        exists = await session.scalar(select(User.id).where(User.id == user_id))
        if not exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "success": False,
                    "error": {
                        "code": "USER_NOT_FOUND",
                        "message": "User not found",
                        "details": {"user_id": user_id},
                    },
                },
            )

        # Count
        count_stmt = select(func.count(UserInsuranceWalletLog.id)).where(UserInsuranceWalletLog.user_id == user_id)
        total = await session.scalar(count_stmt) or 0

        # List
        stmt = (
            select(UserInsuranceWalletLog)
            .where(UserInsuranceWalletLog.user_id == user_id)
            .order_by(UserInsuranceWalletLog.created_at.desc())
            .offset((page - 1) * limit)
            .limit(limit)
        )
        result = await session.execute(stmt)
        rows = result.scalars().all()

        items = [
            AdminUserInsuranceLogItem(
                id=r.id,
                trade_type=r.trade_type,
                trade_item=r.trade_item,
                value=str(r.value),
                before_balance=str(r.before_balance),
                after_balance=str(r.after_balance),
                created_at=r.created_at.isoformat(),
            )
            for r in rows
        ]

        return SuccessResponse(
            data=AdminUserInsuranceLogListResponse(
                items=items,
                total=total,
                page=page,
                limit=limit
            )
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.INTERNAL_ERROR,
                    "message": "Failed to query user insurance wallet logs",
                    "details": str(e),
                },
            },
        )
