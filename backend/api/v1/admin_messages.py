"""
管理员消息管理 API 端点

提供消息的列表、创建与更新接口
"""
from typing import Optional
import logging

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from api.deps import get_db, get_current_admin
from models.admin import Admin
from models.message import Message
from models.message_category import MessageCategory
from schemas.response import SuccessResponse, ErrorCode
from schemas.message import (
    AdminMessageItem,
    AdminMessageListResponse,
    CreateMessageRequest,
    UpdateMessageRequest,
    MessageCategoryItem,
)


logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin/messages", tags=["管理员-消息管理"])


@router.get(
    "",
    response_model=SuccessResponse[AdminMessageListResponse],
    status_code=status.HTTP_200_OK,
    summary="获取消息列表",
    description="管理员获取消息列表，显示分类名称、标题、内容和更新时间"
)
async def get_messages(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    try:
        total = await session.scalar(select(func.count(Message.id)).where(Message.delete_status == 0))
        result = await session.execute(
            select(Message)
            .where(Message.delete_status == 0)
            .order_by(Message.updated_at.desc())
            .offset((page - 1) * limit)
            .limit(limit)
        )
        items = result.scalars().all()
        data_items = [
            AdminMessageItem(
                id=item.id,
                message_category_id=item.message_category_id,
                message_category_name=item.message_category_name,
                title=item.title,
                content=item.content,
                language=item.language,
                updated_at=item.updated_at.isoformat() if item.updated_at else item.created_at.isoformat(),
            )
            for item in items
        ]
        return SuccessResponse(data=AdminMessageListResponse(items=data_items, total=int(total or 0), page=page, limit=limit))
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
    "/categories",
    response_model=SuccessResponse[list[MessageCategoryItem]],
    status_code=status.HTTP_200_OK,
    summary="获取消息分类列表"
)
async def get_message_categories(
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    result = await session.execute(select(MessageCategory).order_by(MessageCategory.id.desc()))
    cats = result.scalars().all()
    return SuccessResponse(data=[MessageCategoryItem(id=c.id, name=c.name, language=c.language) for c in cats])


@router.post(
    "",
    response_model=SuccessResponse[AdminMessageItem],
    status_code=status.HTTP_201_CREATED,
    summary="创建消息"
)
async def create_message(
    request: CreateMessageRequest,
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    try:
        cat = await session.scalar(select(MessageCategory).where(MessageCategory.id == request.message_category_id))
        if not cat:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail={
                "success": False,
                "error": {"code": "CATEGORY_NOT_FOUND", "message": "Message category not found", "details": {"message_category_id": request.message_category_id}}
            })

        item = Message(
            message_category_id=cat.id,
            message_category_name=cat.name,
            title=request.title,
            content=request.content,
            language=request.language or cat.language,
        )
        session.add(item)
        await session.commit()
        await session.refresh(item)

        return SuccessResponse(data=AdminMessageItem(
            id=item.id,
            message_category_id=item.message_category_id,
            message_category_name=item.message_category_name,
            title=item.title,
            content=item.content,
            language=item.language,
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
                    "message": "Failed to create message",
                    "details": str(e),
                },
            },
        )


@router.put(
    "/{message_id}",
    response_model=SuccessResponse[AdminMessageItem],
    status_code=status.HTTP_200_OK,
    summary="更新消息"
)
async def update_message(
    message_id: int,
    request: UpdateMessageRequest,
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    try:
        item = await session.scalar(select(Message).where(Message.id == message_id))
        if not item:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={
                "success": False,
                "error": {"code": "MESSAGE_NOT_FOUND", "message": "Message not found", "details": {"message_id": message_id}}
            })

        if request.title is not None:
            item.title = request.title
        if request.content is not None:
            item.content = request.content
        if request.language is not None:
            item.language = request.language
        if request.message_category_id is not None:
            cat = await session.scalar(select(MessageCategory).where(MessageCategory.id == request.message_category_id))
            if not cat:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail={
                    "success": False,
                    "error": {"code": "CATEGORY_NOT_FOUND", "message": "Message category not found", "details": {"message_category_id": request.message_category_id}}
                })
            item.message_category_id = cat.id
            item.message_category_name = cat.name
            if request.language is None:
                item.language = cat.language

        await session.commit()
        await session.refresh(item)

        return SuccessResponse(data=AdminMessageItem(
            id=item.id,
            message_category_id=item.message_category_id,
            message_category_name=item.message_category_name,
            title=item.title,
            content=item.content,
            language=item.language,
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
                    "message": "Failed to update message",
                    "details": str(e),
                },
            },
        )


@router.delete(
    "/{message_id}",
    response_model=SuccessResponse[AdminMessageItem],
    status_code=status.HTTP_200_OK,
    summary="删除消息"
)
async def delete_message(
    message_id: int,
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    try:
        item = await session.scalar(select(Message).where(Message.id == message_id))
        if not item:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={
                "success": False,
                "error": {"code": "MESSAGE_NOT_FOUND", "message": "Message not found", "details": {"message_id": message_id}}
            })

        item.delete_status = 1
        await session.commit()
        await session.refresh(item)

        return SuccessResponse(data=AdminMessageItem(
            id=item.id,
            message_category_id=item.message_category_id,
            message_category_name=item.message_category_name,
            title=item.title,
            content=item.content,
            language=item.language,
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
                    "message": "Failed to delete message",
                    "details": str(e),
                },
            },
        )
