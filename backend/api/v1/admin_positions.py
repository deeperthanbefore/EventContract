from fastapi import APIRouter, Depends, Query, HTTPException, status
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_

from api.deps import get_db, get_current_admin
from models.admin import Admin
from models.position import Position
from models.user_insurance_wallet_log import UserInsuranceWalletLog
from models.user import User
from schemas.response import SuccessResponse, ErrorCode
from schemas.admin_position import AdminPositionItem, AdminPositionListResponse

router = APIRouter(prefix="/admin/positions", tags=["管理员-合约订单"])

@router.get(
    "",
    response_model=SuccessResponse[AdminPositionListResponse],
    status_code=status.HTTP_200_OK,
)
async def list_positions(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    wallet_address: str | None = Query(None),
    type: int | None = Query(None, ge=0, le=10),
    direction: str | None = Query(None),
    created_at_start: str | None = Query(None),
    created_at_end: str | None = Query(None),
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    try:
        def parse_iso(dt: str) -> datetime:
            s = dt.strip()
            if s.endswith("Z"):
                s = s.replace("Z", "+00:00")
            return datetime.fromisoformat(s)
        
        base_query = (
            select(func.count(Position.id))
            .select_from(Position)
            .join(User, User.id == Position.user_id, isouter=True)
        )
        if wallet_address:
            normalized = wallet_address.lower()
            base_query = base_query.where(func.lower(User.wallet_address).like(f"%{normalized}%"))
        if type is not None:
            base_query = base_query.where(Position.type == type)
        if direction:
            base_query = base_query.where(Position.direction == direction)
        if created_at_start:
            start_dt = parse_iso(created_at_start)
            base_query = base_query.where(Position.created_at >= start_dt)
        if created_at_end:
            end_dt = parse_iso(created_at_end)
            base_query = base_query.where(Position.created_at <= end_dt)
        total = await session.scalar(base_query)

        list_query = (
            select(
                Position,
                User.wallet_address,
                func.coalesce(func.sum(UserInsuranceWalletLog.value), 0).label("insurance_amount"),
            )
            .join(User, User.id == Position.user_id, isouter=True)
            .join(
                UserInsuranceWalletLog,
                and_(
                    UserInsuranceWalletLog.source_id == Position.id,
                    UserInsuranceWalletLog.user_id == Position.user_id,
                    UserInsuranceWalletLog.trade_type == 1,
                ),
                isouter=True,
            )
            .group_by(Position.id, User.wallet_address)
            .order_by(Position.created_at.desc(), Position.id.desc())
            .offset((page - 1) * limit)
            .limit(limit)
        )
        if wallet_address:
            normalized = wallet_address.lower()
            list_query = list_query.where(func.lower(User.wallet_address).like(f"%{normalized}%"))
        if type is not None:
            list_query = list_query.where(Position.type == type)
        if direction:
            list_query = list_query.where(Position.direction == direction)
        if created_at_start:
            start_dt = parse_iso(created_at_start)
            list_query = list_query.where(Position.created_at >= start_dt)
        if created_at_end:
            end_dt = parse_iso(created_at_end)
            list_query = list_query.where(Position.created_at <= end_dt)
        result = await session.execute(list_query)
        rows = result.all()

        items = []
        for pos, wallet, insurance_amount in rows:
            items.append(
                AdminPositionItem(
                    id=pos.id,
                    user_id=pos.user_id,
                    user_wallet_address=wallet,
                    direction=pos.direction,
                    open_price=str(pos.open_price),
                    close_price=str(pos.close_price) if pos.close_price is not None else None,
                    amount=str(pos.amount),
                    insurance_amount=str(insurance_amount),
                    profit_loss=str(pos.profit_loss) if pos.profit_loss is not None else None,
                    timeframe=pos.timeframe,
                    status=pos.status,
                    type=pos.type,
                    settlement_time=pos.settlement_time.isoformat(),
                    created_at=pos.created_at.isoformat(),
                )
            )

        return SuccessResponse(
            data=AdminPositionListResponse(items=items, total=int(total or 0), page=page, limit=limit)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.INTERNAL_ERROR,
                    "message": "Failed to retrieve contract orders",
                    "details": str(e),
                },
            },
        )
