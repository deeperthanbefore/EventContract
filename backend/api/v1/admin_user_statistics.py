from fastapi import APIRouter, Depends, Query, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from api.deps import get_db, get_current_admin
from models.admin import Admin
from models.user_statistics import UserStatistics
from models.user import User
from models.recharge_record import RechargeRecord
from models.withdraw_record import WithdrawRecord
from models.position import Position
from schemas.response import SuccessResponse, ErrorCode
from schemas.user_statistics import AdminUserStatisticsItem, AdminUserStatisticsListResponse


router = APIRouter(prefix="/admin/user-statistics", tags=["管理员-用户统计"])


@router.get(
    "",
    response_model=SuccessResponse[AdminUserStatisticsListResponse],
    status_code=status.HTTP_200_OK,
)
async def list_user_statistics(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    try:
        total = await session.scalar(select(func.count(UserStatistics.id)))

        result = await session.execute(
            select(UserStatistics, User.wallet_address)
            .join(User, User.id == UserStatistics.user_id, isouter=True)
            .order_by(UserStatistics.updated_at.desc(), UserStatistics.id.desc())
            .offset((page - 1) * limit)
            .limit(limit)
        )
        rows = result.all()
        user_ids = [us.user_id for us, _ in rows]

        recharge_map = {}
        if user_ids:
            r_result = await session.execute(
                select(
                    RechargeRecord.user_id,
                    func.count(RechargeRecord.id),
                    func.sum(RechargeRecord.value),
                ).where(RechargeRecord.user_id.in_(user_ids)).group_by(RechargeRecord.user_id)
            )
            for uid, cnt, total_value in r_result.all():
                recharge_map[uid] = (int(cnt or 0), str(total_value or 0))

        withdraw_map = {}
        if user_ids:
            w_result = await session.execute(
                select(
                    WithdrawRecord.user_id,
                    func.count(WithdrawRecord.id),
                    func.sum(WithdrawRecord.value),
                ).where(
                    WithdrawRecord.user_id.in_(user_ids),
                    WithdrawRecord.audit_status == 1,
                ).group_by(WithdrawRecord.user_id)
            )
            for uid, cnt, total_value in w_result.all():
                withdraw_map[uid] = (int(cnt or 0), str(total_value or 0))

        order_map = {}
        if user_ids:
            p_result = await session.execute(
                select(
                    Position.user_id,
                    func.count(Position.id),
                    func.sum(Position.profit_loss),
                ).where(
                    Position.user_id.in_(user_ids),
                    Position.status == 'SETTLED',
                    Position.profit_loss.isnot(None),
                ).group_by(Position.user_id)
            )
            for uid, cnt, total_pl in p_result.all():
                order_map[uid] = (int(cnt or 0), str(total_pl or 0))

        items = []
        for us, wallet in rows:
            r_cnt, r_sum = recharge_map.get(us.user_id, (0, '0'))
            w_cnt, w_sum = withdraw_map.get(us.user_id, (0, '0'))
            o_cnt, o_sum = order_map.get(us.user_id, (0, '0'))
            items.append(
                AdminUserStatisticsItem(
                    id=us.id,
                    user_id=us.user_id,
                    user_wallet_address=wallet,
                    direct_count=us.direct_count,
                    indirect_count=us.indirect_count,
                    team_count=us.team_count,
                    personal_value=us.personal_value,
                    team_value=us.team_value,
                    recharge_count=r_cnt,
                    recharge_total_value=r_sum,
                    withdraw_count=w_cnt,
                    withdraw_total_value=w_sum,
                    order_count=o_cnt,
                    total_profit_loss=o_sum,
                )
            )

        return SuccessResponse(
            data=AdminUserStatisticsListResponse(items=items, total=int(total or 0), page=page, limit=limit)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.INTERNAL_ERROR,
                    "message": "Failed to retrieve team statistics",
                    "details": str(e),
                },
            },
        )
