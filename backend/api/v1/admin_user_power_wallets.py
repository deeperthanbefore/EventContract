from fastapi import APIRouter, Depends, Query, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_
from datetime import datetime
from typing import Optional

from api.deps import get_db, get_current_admin
from models.admin import Admin
from models.user import User
from models.external_user import ExternalUser
from models.user_power_wallet import UserPowerWallet
from schemas.response import SuccessResponse, ErrorCode
from schemas.admin_user_power_wallet import AdminUserPowerWalletItem, AdminUserPowerWalletListResponse


router = APIRouter(prefix="/admin/user-power-wallets", tags=["管理员-用户算力"])


@router.get(
    "",
    response_model=SuccessResponse[AdminUserPowerWalletListResponse],
    status_code=status.HTTP_200_OK,
)
async def list_user_power_wallets(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    wallet_address: Optional[str] = Query(None),
    unilive_id: Optional[str] = Query(None),
    created_at_start: Optional[str] = Query(None),
    created_at_end: Optional[str] = Query(None),
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    try:
        base = (
            select(func.count(func.distinct(UserPowerWallet.id)))
            .outerjoin(User, UserPowerWallet.user_id == User.id)
            .outerjoin(ExternalUser, User.wallet_address == ExternalUser.wallet_address)
        )

        filters = []
        if wallet_address:
            wa = wallet_address.strip().lower()
            filters.append(func.lower(User.wallet_address).like(f"%{wa}%"))
        
        if unilive_id:
            filters.append(ExternalUser.uno == unilive_id)

        start_dt = None
        end_dt = None
        if created_at_start:
            try:
                s = created_at_start.strip()
                if s.endswith("Z"):
                    s = s[:-1] + "+00:00"
                start_dt = datetime.fromisoformat(s)
            except Exception:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={
                        "success": False,
                        "error": {
                            "code": "INVALID_START_TIME",
                            "message": "Invalid start time format",
                            "details": {"created_at_start": created_at_start},
                        },
                    },
                )
        if created_at_end:
            try:
                e = created_at_end.strip()
                if e.endswith("Z"):
                    e = e[:-1] + "+00:00"
                end_dt = datetime.fromisoformat(e)
            except Exception:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={
                        "success": False,
                        "error": {
                            "code": "INVALID_END_TIME",
                            "message": "Invalid end time format",
                            "details": {"created_at_end": created_at_end},
                        },
                    },
                )
        if start_dt:
            filters.append(UserPowerWallet.created_at >= start_dt)
        if end_dt:
            filters.append(UserPowerWallet.created_at <= end_dt)

        if filters:
            base = base.where(and_(*filters))

        total = await session.scalar(base)
        query = (
            select(
                User.wallet_address,
                UserPowerWallet.value,
                UserPowerWallet.level,
                UserPowerWallet.level_type,
                UserPowerWallet.effective_status,
                ExternalUser.uno,
            )
            .outerjoin(User, UserPowerWallet.user_id == User.id)
            .outerjoin(ExternalUser, User.wallet_address == ExternalUser.wallet_address)
            .order_by(UserPowerWallet.created_at.desc())
        )
        if filters:
            query = query.where(and_(*filters))
        query = query.offset((page - 1) * limit).limit(limit)

        result = await session.execute(query)
        rows = result.all()

        items = [
            AdminUserPowerWalletItem(
                wallet_address=r[0],
                value=str(r[1] or 0),
                level=r[2] or 0,
                level_type=r[3] or 0,
                effective_status=r[4] or 0,
                unilive_id=r[5],
            )
            for r in rows
        ]

        return SuccessResponse(
            data=AdminUserPowerWalletListResponse(
                items=items, total=total or 0, page=page, limit=limit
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
                    "message": "Failed to query user power",
                    "details": str(e),
                },
            },
        )

