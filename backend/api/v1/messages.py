from typing import Optional

from fastapi import APIRouter, Depends, Query, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from api.deps import get_db
from models.message import Message
from schemas.response import SuccessResponse, ErrorCode

router = APIRouter(prefix="/messages", tags=["消息"])


@router.get(
    "",
    response_model=SuccessResponse[dict],
    status_code=status.HTTP_200_OK,
)
async def list_messages(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    message_category_id: Optional[int] = Query(default=None),
    language: Optional[str] = Query(default=None),
    session: AsyncSession = Depends(get_db),
):
    try:
        lang = language.strip().lower() if language else None
        if message_category_id is None:
            message_category_id = 1

        conditions = [Message.message_category_id == message_category_id]
        if message_category_id != 2:
            normalized_language = "zh-tw" if lang == "zh-tw" else "en"
            conditions.append(Message.language == normalized_language)

        total = await session.scalar(
            select(func.count(Message.id)).where(*conditions)
        )

        result = await session.execute(
            select(Message)
            .where(*conditions)
            .order_by(Message.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = result.scalars().all()

        data_items = [
            {   
                "id": item.id,
                "message_category_name": item.message_category_name,
                "title": item.title,
                "cover_url": item.cover_url,
                "content": item.content,
                "create_time": item.created_at.strftime("%Y-%m-%d %H:%M") if item.created_at else None,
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
                    "message": "Failed to retrieve message list",
                    "details": str(e),
                },
            },
        )


@router.get(
    "/latest",
    response_model=SuccessResponse[dict],
    status_code=status.HTTP_200_OK,
)
async def latest_message(
    language: Optional[str] = Query(default=None),
    session: AsyncSession = Depends(get_db),
):
    try:
        lang = language.strip().lower() if language else None
        normalized_language = "zh-tw" if lang == "zh-tw" else "en"
        conditions = [Message.message_category_id == 1, Message.language == normalized_language]

        result = await session.execute(
            select(Message)
            .where(*conditions)
            .order_by(Message.created_at.desc(), Message.id.desc())
            .limit(1)
        )
        item = result.scalars().first()

        if not item:
            return SuccessResponse(data=None)

        data_item = {
            "message_category_name": item.message_category_name,
            "title": item.title,
            "cover_url": item.cover_url,
            "content": item.content,
            "create_time": item.created_at.strftime("%Y-%m-%d %H:%M") if item.created_at else None,
        }

        return SuccessResponse(data=data_item)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "success": False,
                "error": {
                    "code": ErrorCode.INTERNAL_ERROR,
                    "message": "Failed to retrieve latest message",
                    "details": str(e),
                },
            },
        )

