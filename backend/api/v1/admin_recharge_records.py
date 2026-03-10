from fastapi import APIRouter, Depends, Query, HTTPException, status
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from api.deps import get_db, get_current_admin
from models.admin import Admin
from models.recharge_record import RechargeRecord
from models.user import User
from models.external_user import ExternalUser
from schemas.response import SuccessResponse, ErrorCode
from schemas.recharge_record import AdminRechargeRecordItem, AdminRechargeRecordListResponse


router = APIRouter(prefix="/admin/recharge-records", tags=["管理员-充值记录管理"])


@router.get(
    "",
    response_model=SuccessResponse[AdminRechargeRecordListResponse],
    status_code=status.HTTP_200_OK,
)
async def list_recharge_records(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    wallet_address: Optional[str] = Query(None),
    unilive_id: Optional[str] = Query(None),
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    try:
        conditions = []
        if wallet_address and wallet_address.strip():
            wa = wallet_address.strip().lower()
            conditions.append(func.lower(User.wallet_address).like(f"%{wa}%"))

        if unilive_id and unilive_id.strip():
            uid = unilive_id.strip()
            conditions.append(ExternalUser.uno == uid)

        total = await session.scalar(
            select(func.count(RechargeRecord.id))
            .join(User, User.id == RechargeRecord.user_id, isouter=True)
            .join(ExternalUser, ExternalUser.wallet_address == User.wallet_address, isouter=True)
            .where(*conditions)
        )

        result = await session.execute(
            select(RechargeRecord, User.wallet_address, ExternalUser.uno)
            .join(User, User.id == RechargeRecord.user_id, isouter=True)
            .join(ExternalUser, ExternalUser.wallet_address == User.wallet_address, isouter=True)
            .where(*conditions)
            .order_by(RechargeRecord.created_at.desc(), RechargeRecord.id.desc())
            .offset((page - 1) * limit)
            .limit(limit)
        )
        rows = result.all()

        items = []
        for rr, wallet, uno in rows:
            items.append(
                AdminRechargeRecordItem(
                    id=rr.id,
                    user_id=rr.user_id,
                    user_wallet_address=wallet,
                    unilive_id=uno,
                    from_address=rr.from_address,
                    to_address=rr.to_address,
                    token_symbol=rr.token_symbol,
                    value=str(rr.value),
                    hash=rr.hash,
                    created_at=rr.created_at.isoformat(),
                )
            )

        return SuccessResponse(
            data=AdminRechargeRecordListResponse(items=items, total=int(total or 0), page=page, limit=limit)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.INTERNAL_ERROR,
                    "message": "Failed to retrieve recharge records",
                    "details": str(e),
                },
            },
        )
