from fastapi import APIRouter, Depends, Query, HTTPException, status
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
import logging

from api.deps import get_db, get_current_admin
from config import settings
from models.admin import Admin
from models.withdraw_record import WithdrawRecord
from models.user import User
from models.external_user import ExternalUser
from schemas.response import SuccessResponse, ErrorCode, ErrorResponse
from schemas.withdraw_record import AdminWithdrawRecordItem, AdminWithdrawRecordListResponse, AuditWithdrawRequest
from services.balance_service import BalanceService
from utils.constants import Constants


logger = logging.getLogger(__name__)


router = APIRouter(prefix="/admin/withdraw-records", tags=["管理员-提现记录管理"])

# 只包含 withdrawUsdt / withdrawTaker 两个方法的最小 ABI（供前端构建合约实例）
WITHDRAW_CONTRACT_ABI = [
    {
        "inputs": [
            {"internalType": "address", "name": "toAddress", "type": "address"},
            {"internalType": "uint256", "name": "amountToWei", "type": "uint256"},
            {"internalType": "uint256", "name": "orderId", "type": "uint256"},
        ],
        "name": "withdrawUsdt",
        "outputs": [],
        "stateMutability": "nonpayable",
        "type": "function",
    },
    {
        "inputs": [
            {"internalType": "address", "name": "toAddress", "type": "address"},
            {"internalType": "uint256", "name": "amountToWei", "type": "uint256"},
            {"internalType": "uint256", "name": "orderId", "type": "uint256"},
        ],
        "name": "withdrawTaker",
        "outputs": [],
        "stateMutability": "nonpayable",
        "type": "function",
    },
]


@router.get(
    "/withdraw-contract-info",
    response_model=SuccessResponse[dict],
    status_code=status.HTTP_200_OK,
    summary="获取提币合约信息",
    description="返回提币合约地址和 ABI，供前端构建合约实例",
)
async def get_withdraw_contract_info(
    current_admin: Admin = Depends(get_current_admin),
):
    return SuccessResponse(data={
        "contract_address": settings.WITHDRAW_CONTRACT_ADDRESS,
        "abi": WITHDRAW_CONTRACT_ABI,
    })


@router.get(
    "",
    response_model=SuccessResponse[AdminWithdrawRecordListResponse],
    status_code=status.HTTP_200_OK,
)
async def list_withdraw_records(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    wallet_address: Optional[str] = Query(None),
    audit_status: Optional[int] = Query(None),
    token_symbol: Optional[str] = Query(None, description="币种筛选: USDT 或 TAKER"),
    unilive_id: Optional[str] = Query(None, description="unilive_id查询"),
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    try:
        conditions = []
        if wallet_address and wallet_address.strip():
            wa = wallet_address.strip().lower()
            conditions.append(func.lower(User.wallet_address).like(f"%{wa}%"))
        if audit_status is not None:
            conditions.append(WithdrawRecord.audit_status == audit_status)
        if token_symbol and token_symbol.strip():
            conditions.append(WithdrawRecord.token_symbol == token_symbol.strip().upper())
        if unilive_id and unilive_id.strip():
            uid = unilive_id.strip()
            conditions.append(ExternalUser.uno == uid)

        total = await session.scalar(
            select(func.count(WithdrawRecord.id))
            .join(User, User.id == WithdrawRecord.user_id, isouter=True)
            .join(ExternalUser, ExternalUser.wallet_address == User.wallet_address, isouter=True)
            .where(*conditions)
        )

        result = await session.execute(
            select(WithdrawRecord, User.wallet_address, ExternalUser.uno)
            .join(User, User.id == WithdrawRecord.user_id, isouter=True)
            .join(ExternalUser, ExternalUser.wallet_address == User.wallet_address, isouter=True)
            .where(*conditions)
            .order_by(WithdrawRecord.created_at.desc(), WithdrawRecord.id.desc())
            .offset((page - 1) * limit)
            .limit(limit)
        )
        rows = result.all()

        items = []
        for wr, wallet, uno in rows:
            items.append(
                AdminWithdrawRecordItem(
                    id=wr.id,
                    user_id=wr.user_id,
                    user_wallet_address=wallet,
                    unilive_id=uno,
                    address=wr.address,
                    token_symbol=wr.token_symbol or "USDT",
                    value=str(wr.value),
                    poundage=str(wr.poundage),
                    actual_value=str(wr.actual_value),
                    audit_status=wr.audit_status,
                    failed_reason=wr.failed_reason,
                    arrived_time=wr.arrived_time.isoformat() if wr.arrived_time else None,
                    created_at=wr.created_at.isoformat(),
                )
            )

        return SuccessResponse(
            data=AdminWithdrawRecordListResponse(items=items, total=int(total or 0), page=page, limit=limit)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.INTERNAL_ERROR,
                    "message": "Failed to retrieve withdrawal records",
                    "details": str(e),
                },
            },
        )


@router.post(
    "/audit",
    response_model=SuccessResponse[dict],
    status_code=status.HTTP_200_OK,
    summary="审核提现申请",
    description="管理员审核提现申请，通过需携带前端调合约后的 tx_hash，拒绝则退回冻结金额"
)
async def audit_withdraw_record(
    req: AuditWithdrawRequest,
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    try:
        # 1. 获取提现记录
        record = await session.get(WithdrawRecord, req.id)
        if not record:
            return ErrorResponse(
                error={
                    "code": ErrorCode.NOT_FOUND,
                    "message": "Withdrawal record not found",
                    "details": None
                }
            )

        # 2. 检查状态（幂等：如果已通过且 tx_hash 一致，直接返回成功）
        if record.audit_status != 0:
            if record.audit_status == 1 and req.tx_hash and record.hash == req.tx_hash:
                return SuccessResponse(data={"id": record.id, "audit_status": record.audit_status})
            return ErrorResponse(
                error={
                    "code": ErrorCode.OPERATION_FAILED,
                    "message": "This record has already been reviewed, do not repeat the operation",
                    "details": {"current_status": record.audit_status}
                }
            )

        balance_service = BalanceService()

        # 根据记录中的 token_symbol 动态确定 chain_id
        token_symbol = record.token_symbol or "USDT"
        chain_id = 1 if token_symbol == "USDT" else 0

        # 3. 审核通过逻辑
        if req.audit_status == 1:
            # 前端已调合约转币，必须携带 tx_hash
            if not req.tx_hash:
                return ErrorResponse(
                    error={
                        "code": ErrorCode.INVALID_PARAMS,
                        "message": "tx_hash is required when approving withdrawal",
                        "details": None
                    }
                )
            record.hash = req.tx_hash

            # 扣除用户冻结金额：先解冻，再扣除
            await balance_service.unfreeze_balance(
                user_id=record.user_id,
                chain_id=chain_id,
                token_symbol=token_symbol,
                token_address=None,
                amount=record.value,
                session=session
            )

            await balance_service.deduct_user_balance(
                user_id=record.user_id,
                chain_id=chain_id,
                token_symbol=token_symbol,
                trade_item=Constants.TRADE_ITEM["WITHDRAWAL"],
                title=f"Withdrawal success ({token_symbol})",
                amount=record.value,
                source_id=record.id,
                session=session
            )

            record.audit_status = 1

        # 4. 审核拒绝逻辑
        elif req.audit_status == 2:
            # 退回冻结金额
            await balance_service.unfreeze_balance(
                user_id=record.user_id,
                chain_id=chain_id,
                token_symbol=token_symbol,
                token_address=None,
                amount=record.value,
                session=session
            )

            record.audit_status = 2
            record.failed_reason = req.reject_reason

        else:
            return ErrorResponse(
                error={
                    "code": ErrorCode.INVALID_PARAMS,
                    "message": "Invalid review status",
                    "details": None
                }
            )

        await session.commit()
        await session.refresh(record)

        return SuccessResponse(data={"id": record.id, "audit_status": record.audit_status})

    except Exception as e:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.INTERNAL_ERROR,
                    "message": "Failed to review withdrawal request",
                    "details": str(e),
                },
            },
        )
