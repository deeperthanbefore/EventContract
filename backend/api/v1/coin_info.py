from typing import Optional

from fastapi import APIRouter, Depends, Query, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from api.deps import get_db
from models.coin_info import CoinInfo
from schemas.response import SuccessResponse, ErrorCode

router = APIRouter(prefix="/coin-info", tags=["币种"])


@router.get(
    "",
    response_model=SuccessResponse[dict],
    status_code=status.HTTP_200_OK,
)
async def list_coin_info(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=7, ge=1, le=100),
    type: int = Query(default=0, ge=0, le=2),
    session: AsyncSession = Depends(get_db),
):
    try:
        conditions = []
        # 过滤已删除的数据
        conditions.append(func.coalesce(CoinInfo.delete_status, 0) == 0)
        conditions.append(func.coalesce(CoinInfo.type, 0) == type)

        total = await session.scalar(
            select(func.count(CoinInfo.id)).where(*conditions)
        )

        result = await session.execute(
            select(CoinInfo)
            .where(*conditions)
            .order_by(CoinInfo.sort.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = result.scalars().all()

        data_items = [
            {
                "name": item.name,
                "symbol": item.symbol,
                "icon_url": item.icon_url,
                #"price": item.price,
                #"change_percent": item.change_percent,
                #"high_price": item.high_price,
                #"low_price": item.low_price,
                #"volume": item.volume,
                #"quote_volume": item.quote_volume,
                #"sort": item.sort,
                #"classification": item.classification,
                #"hot_status": item.hot_status,
                #"new_status": item.new_status,
            }
            for item in items
        ]

        return SuccessResponse(data={
            "total": int(total or 0),
            "page": page,
            "page_size": page_size,
            "items": data_items,
        })
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.INTERNAL_ERROR,
                    "message": "Failed to retrieve coin information",
                    "details": str(e),
                },
            },
        )

