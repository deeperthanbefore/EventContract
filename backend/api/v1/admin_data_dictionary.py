"""
管理员数据字典管理 API 端点

提供管理员专属的数据字典列表查询和修改接口
仅允许经过身份验证的管理员访问
"""
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_db, get_current_admin
from models.admin import Admin
from models.data_dictionary import DataDictionary
from schemas.response import SuccessResponse, ErrorCode
from schemas.data_dictionary import (
    DataDictionaryItem,
    DataDictionaryListResponse,
    UpdateDataDictionaryRequest,
)
from redis_client import redis_client


logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin/data-dictionary", tags=["管理员-数据字典管理"])


@router.get(
    "",
    response_model=SuccessResponse[DataDictionaryListResponse],
    status_code=status.HTTP_200_OK,
    summary="获取数据字典列表（仅显示状态为1）",
    description="管理员查询数据字典列表，仅返回 show_status=1 的条目，支持按名称过滤与分页"
)
async def list_data_dictionary_admin(
    name: Optional[str] = Query(None, description="按名称过滤（模糊匹配）"),
    page: int = Query(1, ge=1, description="页码（从1开始）"),
    limit: int = Query(20, ge=1, le=100, description="每页数量（默认20，最大100）"),
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    logger.info(
        f"Admin fetching data dictionary: name={name}, page={page}, limit={limit}, admin_id={current_admin.id}"
    )
    try:
        base_stmt = select(DataDictionary).where(DataDictionary.show_status == 1)
        count_stmt = select(func.count()).select_from(DataDictionary).where(DataDictionary.show_status == 1)

        if name:
            like = f"%{name}%"
            base_stmt = base_stmt.where(DataDictionary.name.ilike(like))
            count_stmt = count_stmt.where(DataDictionary.name.ilike(like))

        total = await session.scalar(count_stmt)
        offset = (page - 1) * limit
        result = await session.execute(base_stmt.order_by(DataDictionary.id.desc()).offset(offset).limit(limit))
        items = result.scalars().all()

        response = DataDictionaryListResponse.from_models(items=items, total=total or 0, page=page, limit=limit)
        return SuccessResponse(data=response)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.INTERNAL_ERROR,
                    "message": "Failed to retrieve data dictionary",
                    "details": str(e),
                },
            },
        )


@router.put(
    "/{name}",
    response_model=SuccessResponse[DataDictionaryItem],
    status_code=status.HTTP_200_OK,
    summary="更新数据字典值",
    description="管理员更新指定名称的数据字典，仅允许修改 value 字段。可选择富文本或普通内容（仅用于前端编辑器选择）。"
)
async def update_data_dictionary_value(
    name: str,
    request: UpdateDataDictionaryRequest,
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    logger.info(
        f"Admin updating data dictionary: name={name}, admin_id={current_admin.id}, rich_text={request.rich_text}"
    )
    try:
        result = await session.execute(select(DataDictionary).where(DataDictionary.name == name))
        item = result.scalar_one_or_none()
        if not item:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "success": False,
                    "error": {
                        "code": "DATA_DICTIONARY_NOT_FOUND",
                        "message": "Data dictionary not found",
                        "details": {"name": name},
                    },
                },
            )

        item.value = request.value
        await session.commit()
        await session.refresh(item)

        # 清除 Redis 中可能残留的旧缓存 key
        await redis_client.delete(f"data_dictionary:{name}")

        response = DataDictionaryItem(name=item.name, value=item.value, comment=item.comment)
        return SuccessResponse(data=response)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.INTERNAL_ERROR,
                    "message": "Failed to update data dictionary",
                    "details": str(e),
                },
            },
        )

