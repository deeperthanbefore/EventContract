import logging
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_db, get_current_user, get_redis_client
from schemas.response import SuccessResponse, ErrorCode
from schemas.financing import (
    FinancingProductResponse,
    FinancingProductListResponse,
    JoinFinancingRequest,
    MemberFinancingRecordResponse,
    MemberFinancingListResponse,
)
from services.balance_service import BalanceService
from services.insurance_wallet_service import InsuranceWalletService
from utils.constants import Constants
from models.user import User
from models.financing_product import FinancingProduct
from models.member_financing import MemberFinancing
from redis_client import RedisClient


logger = logging.getLogger(__name__)


router = APIRouter(prefix="/financing", tags=["理财"])


@router.get(
    "/products",
    response_model=SuccessResponse[FinancingProductListResponse],
    status_code=status.HTTP_200_OK,
    summary="获取理财产品列表"
)
async def get_financing_products(
    page: int = Query(default=1, ge=1, description="页码（从1开始）"),
    page_size: int = Query(default=20, ge=1, le=100, description="每页数量（1-100）"),
    session: AsyncSession = Depends(get_db)
):
    try:
        # 查询总数
        result_all = await session.execute(
            select(FinancingProduct).order_by(FinancingProduct.period.asc())
        )
        all_items = result_all.scalars().all()
        total = len(all_items)

        # 简单分页（本地切片）
        start = (page - 1) * page_size
        end = start + page_size
        items_slice = all_items[start:end]

        items = []
        for m in items_slice:
            expect_income = (m.income_ratio * Decimal("0.01") * Decimal(m.period))
            items.append(
                FinancingProductResponse(
                    id=m.id,
                    name=m.name,
                    period=m.period,
                    min_amount=str(m.min_amount),
                    max_amount=str(m.max_amount),
                    income_ratio=f"{m.income_ratio:.2f}",
                    expect_income=str(expect_income),
                )
            )

        response = FinancingProductListResponse(
            total=total,
            items=items
        )
        return SuccessResponse(data=response)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.DATABASE_ERROR,
                    "message": "Failed to retrieve financing products",
                    "details": str(e)
                }
            }
        )


@router.post(
    "/join",
    response_model=SuccessResponse[MemberFinancingRecordResponse],
    status_code=status.HTTP_200_OK,
    summary="会员参与理财"
)
async def join_financing(
    req: JoinFinancingRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    redis_client: RedisClient = Depends(get_redis_client),
):
    lock_key = f"lock:financing_join:{current_user.id}:{req.product_id}"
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
        # 查询产品
        result = await session.execute(
            select(FinancingProduct).where(FinancingProduct.id == req.product_id)
        )
        product = result.scalar_one_or_none()
        if not product or product.delete_status != 0:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "success": False,
                    "error": {
                        "code": ErrorCode.USER_NOT_FOUND,
                        "message": "Financing product not found or offline",
                        "details": {"product_id": req.product_id}
                    }
                }
            )

        amount = Decimal(req.amount)
        # 校验金额范围
        if amount < product.min_amount or amount > product.max_amount:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "success": False,
                    "error": {
                        "code": ErrorCode.INVALID_AMOUNT,
                        "message": "Subscription amount is outside the allowed range",
                        "details": {
                            "min": str(product.min_amount),
                            "max": str(product.max_amount),
                            "input": str(amount)
                        }
                    }
                }
            )

        # 扣款（平台内资产：，链ID=0）
        balance_service = BalanceService()
        token_symbol = Constants.PLATFORM_TOKEN_SYMBOL
        chain_id = 0

        # 校验可用余额
        balance = await balance_service.get_or_create_balance(
            user_id=current_user.id,
            chain_id=chain_id,
            token_symbol=token_symbol,
            token_address=None,
            session=session
        )
        available_balance = balance.balance - balance.frozen_balance
        if available_balance < amount:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "success": False,
                    "error": {
                        "code": ErrorCode.INSUFFICIENT_BALANCE,
                        "message": "Insufficient balance, financing subscription failed",
                        "details": {
                            "required": str(amount),
                            "symbol": token_symbol,
                            "available": str(available_balance)
                        }
                    }
                }
            )

        # 扣款并记录日志
        await balance_service.deduct_user_balance(
            user_id=current_user.id,
            chain_id=chain_id,
            token_symbol=token_symbol,
            trade_item=Constants.TRADE_ITEM["JOIN_FINANCING"],
            title="Join Financing",
            amount=amount,
            source_id=product.id,
            session=session
        )

        # 计算分配比例：80% 理财，20% 保险
        financing_ratio = Decimal("0.8")
        insurance_ratio = Decimal("0.2")
        financing_amount = amount * financing_ratio
        insurance_amount = amount * insurance_ratio

        # 20% 添加到保险钱包
        insurance_service = InsuranceWalletService()
        await insurance_service.add_balance(
            user_id=current_user.id,
            amount=insurance_amount,
            title="Financing Insurance Deposit",
            trade_item=Constants.TRADE_ITEM["INSURANCE_EXPENSE"],
            source_id=product.id,
            session=session,
        )

        # 创建会员理财记录（80% 金额）
        record = MemberFinancing(
            user_id=current_user.id,
            product_id=product.id,
            amount=financing_amount,
            period=product.period,
            income_ratio=product.income_ratio,
            output_day=0,
            output_amount=Decimal("0"),
            status=1,
        )
        session.add(record)
        await session.flush()
        await session.refresh(record)
        await session.commit()
        await redis_client.release_lock(lock_key)
        return SuccessResponse(data=MemberFinancingRecordResponse.from_model(record))
    except HTTPException as http_exc:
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
                    "message": "Financing subscription failed",
                    "details": str(e)
                }
            }
        )


@router.get(
    "/records",
    response_model=SuccessResponse[MemberFinancingListResponse],
    status_code=status.HTTP_200_OK,
    summary="获取会员理财记录列表"
)
async def get_member_financing_records(
    status_filter: Optional[int] = Query(default=None, description="状态筛选 0->已结束; 1->产出中"),
    page: int = Query(default=1, ge=1, description="页码（从1开始）"),
    page_size: int = Query(default=20, ge=1, le=100, description="每页数量（1-100）"),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    try:
        stmt = (
            select(MemberFinancing, FinancingProduct.name)
            .join(FinancingProduct, MemberFinancing.product_id == FinancingProduct.id, isouter=True)
            .where(MemberFinancing.user_id == current_user.id)
        )
        if status_filter is not None:
            stmt = stmt.where(MemberFinancing.status == status_filter)

        result = await session.execute(stmt)
        rows = result.all()

        total = len(rows)
        start = (page - 1) * page_size
        end = start + page_size
        items_slice = rows[start:end]

        items = [
            MemberFinancingRecordResponse.from_model(record, product_name=name)
            for record, name in items_slice
        ]

        response = MemberFinancingListResponse(total=total, items=items)
        return SuccessResponse(data=response)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.DATABASE_ERROR,
                    "message": "Failed to retrieve financing records",
                    "details": str(e)
                }
            }
        )
