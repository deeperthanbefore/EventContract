"""
管理员理财产品管理 API 端点

提供理财产品的列表、创建、更新与删除接口
仅允许经过身份验证的管理员访问
"""
from decimal import Decimal
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from api.deps import get_db, get_current_admin
from models.admin import Admin
from models.financing_product import FinancingProduct
from schemas.response import SuccessResponse, ErrorCode
from schemas.financing_product import (
    AdminFinancingProductItem,
    AdminFinancingProductListResponse,
    CreateFinancingProductRequest,
    UpdateFinancingProductRequest,
)


logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin/financing-products", tags=["管理员-理财产品管理"])


@router.get(
    "",
    response_model=SuccessResponse[AdminFinancingProductListResponse],
    status_code=status.HTTP_200_OK,
    summary="获取理财产品列表",
    description="管理员获取理财产品列表，仅显示未删除的数据(delete_status=0)"
)
async def get_financing_products(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    try:
        total = await session.scalar(select(func.count(FinancingProduct.id)).where(FinancingProduct.delete_status == 0))
        result = await session.execute(
            select(FinancingProduct)
            .where(FinancingProduct.delete_status == 0)
            .order_by(FinancingProduct.updated_at.desc())
            .offset((page - 1) * limit)
            .limit(limit)
        )
        items = result.scalars().all()

        def to_str_decimal(val: Decimal | None) -> str:
            return str(val or Decimal("0"))

        data_items = [
            AdminFinancingProductItem(
                id=item.id,
                name=item.name,
                period=item.period,
                min_amount=to_str_decimal(item.min_amount),
                max_amount=to_str_decimal(item.max_amount),
                income_ratio=to_str_decimal(item.income_ratio),
                updated_at=item.updated_at.isoformat() if item.updated_at else item.created_at.isoformat(),
            )
            for item in items
        ]
        return SuccessResponse(data=AdminFinancingProductListResponse(items=data_items, total=int(total or 0), page=page, limit=limit))
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.INTERNAL_ERROR,
                    "message": "Failed to retrieve financing product list",
                    "details": str(e),
                },
            },
        )


@router.post(
    "",
    response_model=SuccessResponse[AdminFinancingProductItem],
    status_code=status.HTTP_201_CREATED,
    summary="创建理财产品"
)
async def create_financing_product(
    request: CreateFinancingProductRequest,
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    try:
        item = FinancingProduct(
            name=request.name,
            period=request.period,
            min_amount=Decimal(request.min_amount),
            max_amount=Decimal(request.max_amount),
            income_ratio=Decimal(request.income_ratio),
        )
        session.add(item)
        await session.commit()
        await session.refresh(item)

        return SuccessResponse(data=AdminFinancingProductItem(
            id=item.id,
            name=item.name,
            period=item.period,
            min_amount=str(item.min_amount),
            max_amount=str(item.max_amount),
            income_ratio=str(item.income_ratio),
            updated_at=item.updated_at.isoformat() if item.updated_at else item.created_at.isoformat(),
        ))
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.INTERNAL_ERROR,
                    "message": "Failed to create financing product",
                    "details": str(e),
                },
            },
        )


@router.put(
    "/{product_id}",
    response_model=SuccessResponse[AdminFinancingProductItem],
    status_code=status.HTTP_200_OK,
    summary="更新理财产品"
)
async def update_financing_product(
    product_id: int,
    request: UpdateFinancingProductRequest,
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    try:
        item = await session.scalar(select(FinancingProduct).where(FinancingProduct.id == product_id))
        if not item:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={
                "success": False,
                "error": {"code": "PRODUCT_NOT_FOUND", "message": "Financing product not found", "details": {"product_id": product_id}}
            })

        if request.name is not None:
            item.name = request.name
        if request.period is not None:
            item.period = request.period
        if request.min_amount is not None:
            item.min_amount = Decimal(request.min_amount)
        if request.max_amount is not None:
            item.max_amount = Decimal(request.max_amount)
        if request.income_ratio is not None:
            item.income_ratio = Decimal(request.income_ratio)

        await session.commit()
        await session.refresh(item)

        return SuccessResponse(data=AdminFinancingProductItem(
            id=item.id,
            name=item.name,
            period=item.period,
            min_amount=str(item.min_amount),
            max_amount=str(item.max_amount),
            income_ratio=str(item.income_ratio),
            updated_at=item.updated_at.isoformat() if item.updated_at else item.created_at.isoformat(),
        ))
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.INTERNAL_ERROR,
                    "message": "Failed to update financing product",
                    "details": str(e),
                },
            },
        )


@router.delete(
    "/{product_id}",
    response_model=SuccessResponse[AdminFinancingProductItem],
    status_code=status.HTTP_200_OK,
    summary="删除理财产品"
)
async def delete_financing_product(
    product_id: int,
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    try:
        item = await session.scalar(select(FinancingProduct).where(FinancingProduct.id == product_id))
        if not item:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={
                "success": False,
                "error": {"code": "PRODUCT_NOT_FOUND", "message": "Financing product not found", "details": {"product_id": product_id}}
            })

        item.delete_status = 1
        await session.commit()
        await session.refresh(item)

        return SuccessResponse(data=AdminFinancingProductItem(
            id=item.id,
            name=item.name,
            period=item.period,
            min_amount=str(item.min_amount),
            max_amount=str(item.max_amount),
            income_ratio=str(item.income_ratio),
            updated_at=item.updated_at.isoformat() if item.updated_at else item.created_at.isoformat(),
        ))
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.INTERNAL_ERROR,
                    "message": "Failed to delete financing product",
                    "details": str(e),
                },
            },
        )

