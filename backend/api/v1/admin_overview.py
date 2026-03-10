from datetime import datetime, timezone, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from api.deps import get_db, get_current_admin
from models.admin import Admin
from models.user import User
from models.external_user import ExternalUser
from models.recharge_record import RechargeRecord
from models.withdraw_record import WithdrawRecord
from models.position import Position
from models.user_investment import UserInvestment
from schemas.response import SuccessResponse, ErrorCode
from schemas.admin_overview import AdminOverviewResponse


router = APIRouter(prefix="/admin/overview", tags=["管理员-概览"])


def fmt2(v: Decimal | None) -> str:
    if v is None:
        return "0.00"
    return f"{Decimal(v):.2f}"


@router.get(
    "",
    response_model=SuccessResponse[AdminOverviewResponse],
    status_code=status.HTTP_200_OK,
)
async def get_overview(
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    try:
        now = datetime.now(timezone.utc)
        start = datetime(now.year, now.month, now.day, tzinfo=timezone.utc)
        end = start + timedelta(days=1)

        total_users = await session.scalar(select(func.count(User.id)))
        today_users = await session.scalar(
            select(func.count(User.id)).where(User.created_at >= start, User.created_at < end)
        )
        
        # 统计 Unilive 已绑定钱包会员 (ExternalUser.wallet_address 不为空)
        total_unilive_bound_users = await session.scalar(
            select(func.count(ExternalUser.uid)).where(ExternalUser.wallet_address.isnot(None))
        )

        total_recharge_usdt_val = await session.scalar(
            select(func.sum(RechargeRecord.value)).where(
                RechargeRecord.status == 1,
                RechargeRecord.token_symbol == "USDT"
            )
        )
        today_recharge_usdt_val = await session.scalar(
            select(func.sum(RechargeRecord.value)).where(
                RechargeRecord.status == 1,
                RechargeRecord.token_symbol == "USDT",
                RechargeRecord.created_at >= start, 
                RechargeRecord.created_at < end
            )
        )

        total_recharge_taker_val = await session.scalar(
            select(func.sum(RechargeRecord.value)).where(
                RechargeRecord.status == 1,
                RechargeRecord.token_symbol == "TAKER"
            )
        )
        today_recharge_taker_val = await session.scalar(
            select(func.sum(RechargeRecord.value)).where(
                RechargeRecord.status == 1,
                RechargeRecord.token_symbol == "TAKER",
                RechargeRecord.created_at >= start, 
                RechargeRecord.created_at < end
            )
        )

        total_withdraw_usdt_val = await session.scalar(
            select(func.sum(WithdrawRecord.value)).where(
                WithdrawRecord.audit_status == 1,
                WithdrawRecord.token_symbol == "USDT"
            )
        )
        today_withdraw_usdt_val = await session.scalar(
            select(func.sum(WithdrawRecord.value)).where(
                WithdrawRecord.audit_status == 1,
                WithdrawRecord.token_symbol == "USDT",
                WithdrawRecord.created_at >= start,
                WithdrawRecord.created_at < end,
            )
        )

        total_withdraw_taker_val = await session.scalar(
            select(func.sum(WithdrawRecord.value)).where(
                WithdrawRecord.audit_status == 1,
                WithdrawRecord.token_symbol == "TAKER"
            )
        )
        today_withdraw_taker_val = await session.scalar(
            select(func.sum(WithdrawRecord.value)).where(
                WithdrawRecord.audit_status == 1,
                WithdrawRecord.token_symbol == "TAKER",
                WithdrawRecord.created_at >= start,
                WithdrawRecord.created_at < end,
            )
        )

        # 统计合约申购总金额 (source_type=0, status=1)
        total_investment_contract_val = await session.scalar(
            select(func.sum(UserInvestment.amount)).where(
                UserInvestment.source_type == 0,
                UserInvestment.status == 1
            )
        )

        # 统计赔付申购总金额 (source_type=1, status=1)
        total_investment_insurance_val = await session.scalar(
            select(func.sum(UserInvestment.amount)).where(
                UserInvestment.source_type == 1,
                UserInvestment.status == 1
            )
        )

        # 统计内部申购总金额 (source_type=2, status=1)
        total_investment_internal_val = await session.scalar(
            select(func.sum(UserInvestment.amount)).where(
                UserInvestment.source_type == 2,
                UserInvestment.status == 1
            )
        )

        total_turnover_val = await session.scalar(
            select(func.sum(Position.amount)).where(Position.status == "SETTLED")
        )
        today_turnover_val = await session.scalar(
            select(func.sum(Position.amount)).where(
                Position.status == "SETTLED",
                Position.created_at >= start,
                Position.created_at < end,
            )
        )

        total_profit_val = await session.scalar(
            select(func.sum(Position.profit_loss)).where(
                Position.status == "SETTLED",
                Position.profit_loss.isnot(None),
            )
        )
        today_profit_val = await session.scalar(
            select(func.sum(Position.profit_loss)).where(
                Position.status == "SETTLED",
                Position.profit_loss.isnot(None),
                Position.created_at >= start,
                Position.created_at < end,
            )
        )

        data = AdminOverviewResponse(
            total_users=int(total_users or 0),
            today_users=int(today_users or 0),
            total_unilive_bound_users=int(total_unilive_bound_users or 0),
            total_recharge_usdt=fmt2(total_recharge_usdt_val),
            today_recharge_usdt=fmt2(today_recharge_usdt_val),
            total_recharge_taker=fmt2(total_recharge_taker_val),
            today_recharge_taker=fmt2(today_recharge_taker_val),
            total_withdraw_usdt=fmt2(total_withdraw_usdt_val),
            today_withdraw_usdt=fmt2(today_withdraw_usdt_val),
            total_withdraw_taker=fmt2(total_withdraw_taker_val),
            today_withdraw_taker=fmt2(today_withdraw_taker_val),
            total_investment_contract=fmt2(total_investment_contract_val),
            total_investment_insurance=fmt2(total_investment_insurance_val),
            total_investment_internal=fmt2(total_investment_internal_val),
            total_turnover=fmt2(total_turnover_val),
            today_turnover=fmt2(today_turnover_val),
            total_profit=fmt2(total_profit_val),
            today_profit=fmt2(today_profit_val),
        )

        return SuccessResponse(data=data)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.INTERNAL_ERROR,
                    "message": "Failed to retrieve overview data",
                    "details": str(e),
                },
            },
        )

