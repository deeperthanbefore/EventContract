import logging
import os
import asyncio
import boto3
from botocore.exceptions import ClientError
from typing import Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status, File, UploadFile as FastAPIUploadFile, Form
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_db, get_current_admin
from config import settings
from models.admin import Admin
from models.upload_file import UploadFile
from schemas.response import SuccessResponse
from schemas.upload_file import UploadFileItem, UploadFileListResponse


logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin/upload-files", tags=["管理员-文件管理"])


def _upload_file_to_s3_sync(
    file_obj,
    key: str,
    content_type: str,
) -> None:
    """
    同步上传文件到 S3。
    该函数会被放到线程池执行，避免阻塞事件循环。
    """
    s3 = boto3.client(
        "s3",
        region_name=settings.AWS_S3_REGION,
        aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
    )
    file_obj.seek(0)
    s3.upload_fileobj(
        Fileobj=file_obj,
        Bucket=settings.AWS_S3_BUCKET_NAME,
        Key=key,
        ExtraArgs={
            "ACL": settings.AWS_S3_ACL,
            "ContentType": content_type,
        },
    )


@router.get(
    "",
    response_model=SuccessResponse[UploadFileListResponse],
    status_code=status.HTTP_200_OK,
)
async def list_upload_files(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    stmt = select(UploadFile).order_by(UploadFile.created_at.desc()).offset((page - 1) * limit).limit(limit)
    result = await session.execute(stmt)
    rows = result.scalars().all()
    count_stmt = select(UploadFile)
    count_result = await session.execute(count_stmt)
    total = len(count_result.scalars().all())
    def build_url_for_item(stored_url: Optional[str]) -> Optional[str]:
        return stored_url

    items = []
    for r in rows:
        item_url = build_url_for_item(r.url)
        items.append(
            UploadFileItem(
                id=r.id,
                name=r.name,
                url=item_url,
                note=r.note,
                created_at=r.created_at.isoformat(),
            )
        )
    return SuccessResponse(data=UploadFileListResponse(items=items, total=total, page=page, limit=limit))


@router.post(
    "/upload",
    response_model=SuccessResponse[UploadFileItem],
    status_code=status.HTTP_200_OK,
)
async def upload_file(
    file: FastAPIUploadFile = File(...),
    note: Optional[str] = Form(None),
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    key = f"uploads/{uuid4().hex}_{file.filename}"
    content_type = getattr(file, "content_type", None) or "application/octet-stream"
    logger.info(f"开始上传文件到S3: filename={file.filename}, key={key}, content_type={content_type}")

    try:
        await asyncio.to_thread(
            _upload_file_to_s3_sync,
            file.file,
            key,
            content_type,
        )
        logger.info(f"S3上传成功: filename={file.filename}, key={key}")
        await file.close()
    except ClientError as e:
        logger.error(f"S3上传失败: filename={file.filename}, key={key}, error={e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail={"success": False, "error": {"code": "S3_UPLOAD_FAILED", "message": "Failed to upload file to S3", "details": None}})
    except Exception as e:
        logger.error(f"S3上传异常: filename={file.filename}, key={key}, error={e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail={"success": False, "error": {"code": "S3_UPLOAD_EXCEPTION", "message": "Exception while uploading file to S3", "details": None}})

    if settings.AWS_S3_BASE_URL:
        base = settings.AWS_S3_BASE_URL.rstrip("/")
        url = f"{base}/{key}"
    else:
        url = f"https://{settings.AWS_S3_BUCKET_NAME}.s3.{settings.AWS_S3_REGION}.amazonaws.com/{key}"

    obj = UploadFile(name=file.filename, url=url, note=note)
    session.add(obj)
    await session.flush()
    await session.commit()

    item = UploadFileItem(
        id=obj.id,
        name=obj.name,
        url=url,
        note=obj.note,
        created_at=obj.created_at.isoformat(),
    )
    return SuccessResponse(data=item)
