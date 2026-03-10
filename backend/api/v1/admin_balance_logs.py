from typing import Optional
from datetime import datetime
import logging

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, desc

from api.deps import get_db, get_current_admin
from models.admin import Admin
from models.user_balance_log import UserBalanceLog
from models.user import User
from models.external_user import ExternalUser
from schemas.response import SuccessResponse
from schemas.admin_balance_log import AdminBalanceLogListResponse, AdminBalanceLogItem

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin/balance-logs", tags=["管理员-余额流水管理"])

@router.get(
    "",
    response_model=SuccessResponse[AdminBalanceLogListResponse],
    summary="获取余额流水列表",
)
async def list_balance_logs(
    page: int = Query(1, ge=1, description="页码"),
    limit: int = Query(20, ge=1, le=100, description="每页数量"),
    unilive_id: Optional[str] = Query(None, description="UniLive ID"),
    wallet_address: Optional[str] = Query(None, description="钱包地址"),
    token_symbol: Optional[str] = Query(None, description="代币符号"),
    trade_type: Optional[int] = Query(None, description="交易类型"),
    trade_item: Optional[int] = Query(None, description="交易项目"),
    start_time: Optional[datetime] = Query(None, description="开始时间"),
    end_time: Optional[datetime] = Query(None, description="结束时间"),
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    # 构建查询
    query = (
        select(UserBalanceLog, User.wallet_address, ExternalUser.uno)
        .join(User, UserBalanceLog.user_id == User.id)
        .join(ExternalUser, User.wallet_address == ExternalUser.wallet_address, isouter=True)
    )

    filters = []
    if wallet_address:
        filters.append(User.wallet_address.ilike(f"%{wallet_address}%"))
    if unilive_id:
        filters.append(ExternalUser.uno == unilive_id)
    if token_symbol:
        filters.append(UserBalanceLog.token_symbol.ilike(f"%{token_symbol}%"))
    if trade_type is not None:
        filters.append(UserBalanceLog.trade_type == trade_type)
    if trade_item is not None:
        filters.append(UserBalanceLog.trade_item == trade_item)
    if start_time:
        filters.append(UserBalanceLog.created_at >= start_time)
    if end_time:
        filters.append(UserBalanceLog.created_at <= end_time)

    if filters:
        query = query.where(*filters)

    # 获取总数
    count_query = select(func.count()).select_from(query.subquery())
    total = await session.scalar(count_query) or 0

    # 分页查询
    query = query.order_by(desc(UserBalanceLog.created_at), desc(UserBalanceLog.id))
    query = query.offset((page - 1) * limit).limit(limit)
    
    result = await session.execute(query)
    rows = result.all()

    items = []
    for log, address, uno in rows:
        items.append(AdminBalanceLogItem(
            id=log.id,
            user_id=log.user_id,
            unilive_id=uno,
            wallet_address=address,
            token_symbol=log.token_symbol,
            trade_type=log.trade_type,
            trade_item=log.trade_item,
            title=log.title,
            note=log.note,
            value=str(log.value),
            before_balance=str(log.before_balance),
            after_balance=str(log.after_balance),
            created_at=log.created_at
        ))

    return SuccessResponse(
        data=AdminBalanceLogListResponse(
            total=total,
            page=page,
            page_size=limit,
            items=items
        )
    )
