from typing import Optional
import logging
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from sqlalchemy.exc import SQLAlchemyError
from api.deps import get_db, get_current_admin
from models.admin import Admin
from models.coin_info import CoinInfo
from schemas.response import SuccessResponse, ErrorCode, ErrorResponse


logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin/coin-info", tags=["管理员-币种管理"])


@router.get(
    "",
    response_model=SuccessResponse[dict],
    status_code=status.HTTP_200_OK,
    summary="查询币种列表",
    description="支持按名称模糊查询与分页，过滤已删除数据"
)
async def list_coin_info(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    name: Optional[str] = Query(None),
    type: Optional[int] = Query(None, ge=0, le=2),
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    try:
        conditions = [func.coalesce(CoinInfo.delete_status, 0) == 0]
        if name and name.strip():
            n = name.strip().lower()
            conditions.append(func.lower(CoinInfo.name).like(f"%{n}%"))
        if type is not None:
            conditions.append(func.coalesce(CoinInfo.type, 0) == type)

        total = await session.scalar(
            select(func.count(CoinInfo.id)).where(*conditions)
        )

        result = await session.execute(
            select(CoinInfo)
            .where(*conditions)
            .order_by(CoinInfo.sort.asc().nulls_last(), CoinInfo.id.desc())
            .offset((page - 1) * limit)
            .limit(limit)
        )
        items = result.scalars().all()

        data_items = [
            {
                "id": item.id,
                "name": item.name,
                "symbol": item.symbol,
                "icon_url": item.icon_url,
                "type": item.type,
                "sort": item.sort,
                "created_at": item.created_at.isoformat(),
            }
            for item in items
        ]

        return SuccessResponse(data={"items": data_items, "total": int(total or 0), "page": page, "limit": limit})
    except SQLAlchemyError as e:
        logger.error(f"查询币种列表失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.DATABASE_ERROR,
                    "message": "Failed to query coin list",
                    "details": None,
                },
            },
        )
    except Exception as e:
        logger.error(f"获取币种列表失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.INTERNAL_ERROR,
                    "message": "Failed to retrieve coin list",
                    "details": None,
                },
            },
        )


@router.post(
    "",
    response_model=SuccessResponse[dict],
    status_code=status.HTTP_200_OK,
    summary="新增币种",
)
async def create_coin_info(
    body: dict,
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    try:
        name = (body.get("name") or "").strip()
        symbol = (body.get("symbol") or "").strip()
        icon_url = (body.get("icon_url") or None)
        sort = body.get("sort")
        type_val = body.get("type", 0)

        if not name or not symbol:
            return ErrorResponse(
                error={
                    "code": ErrorCode.INVALID_PARAMS,
                    "message": "name and symbol are required",
                    "details": None,
                }
            )
        if type_val not in [0, 1, 2]:
            return ErrorResponse(
                error={
                    "code": ErrorCode.INVALID_PARAMS,
                    "message": "type must be 0/1/2",
                    "details": None,
                }
            )

        item = CoinInfo(
            name=name,
            symbol=symbol,
            icon_url=icon_url,
            type=type_val,
            sort=sort,
            delete_status=0,
        )
        session.add(item)
        await session.commit()
        await session.refresh(item)

        return SuccessResponse(data={"id": item.id})
    except SQLAlchemyError as e:
        await session.rollback()
        logger.error(f"新增币种失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.DATABASE_ERROR,
                    "message": "Failed to create coin",
                    "details": None,
                },
            },
        )
    except Exception as e:
        await session.rollback()
        logger.error(f"新增币种发生错误: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.INTERNAL_ERROR,
                    "message": "Failed to create coin",
                    "details": None,
                },
            },
        )


@router.patch(
    "/{id}",
    response_model=SuccessResponse[dict],
    status_code=status.HTTP_200_OK,
    summary="更新币种",
)
async def update_coin_info(
    id: int,
    body: dict,
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    try:
        item = await session.get(CoinInfo, id)
        if not item or (item.delete_status or 0) == 1:
            return ErrorResponse(
                error={
                    "code": ErrorCode.NOT_FOUND,
                    "message": "Coin not found",
                    "details": None,
                }
            )

        name = body.get("name")
        symbol = body.get("symbol")
        icon_url = body.get("icon_url")
        sort = body.get("sort")
        type_val = body.get("type")

        if name is not None:
            item.name = name.strip()
        if symbol is not None:
            item.symbol = symbol.strip()
        if icon_url is not None:
            item.icon_url = icon_url
        if sort is not None:
            item.sort = sort
        if type_val is not None:
            if type_val not in [0, 1, 2]:
                return ErrorResponse(
                    error={
                        "code": ErrorCode.INVALID_PARAMS,
                        "message": "type must be 0/1/2",
                        "details": None,
                    }
                )
            item.type = type_val

        await session.commit()
        await session.refresh(item)

        return SuccessResponse(data={"id": item.id})
    except SQLAlchemyError as e:
        await session.rollback()
        logger.error(f"更新币种失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.DATABASE_ERROR,
                    "message": "Failed to update coin",
                    "details": None,
                },
            },
        )
    except Exception as e:
        await session.rollback()
        logger.error(f"更新币种发生错误: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.INTERNAL_ERROR,
                    "message": "Failed to update coin",
                    "details": None,
                },
            },
        )


@router.delete(
    "/{id}",
    response_model=SuccessResponse[dict],
    status_code=status.HTTP_200_OK,
    summary="删除币种（软删除）",
)
async def delete_coin_info(
    id: int,
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    try:
        item = await session.get(CoinInfo, id)
        if not item or (item.delete_status or 0) == 1:
            return ErrorResponse(
                error={
                    "code": ErrorCode.NOT_FOUND,
                    "message": "Coin not found",
                    "details": None,
                }
            )

        item.delete_status = 1
        await session.commit()
        await session.refresh(item)

        return SuccessResponse(data={"id": item.id})
    except SQLAlchemyError as e:
        await session.rollback()
        logger.error(f"删除币种失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.DATABASE_ERROR,
                    "message": "Failed to delete coin",
                    "details": None,
                },
            },
        )
    except Exception as e:
        await session.rollback()
        logger.error(f"删除币种发生错误: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.INTERNAL_ERROR,
                    "message": "Failed to delete coin",
                    "details": None,
                },
            },
        )
