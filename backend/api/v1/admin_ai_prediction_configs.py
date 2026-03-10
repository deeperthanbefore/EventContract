import logging
from typing import Optional, Any
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from api.deps import get_db, get_current_admin
from models.admin import Admin
from models.ai_prediction_config import AIPredictionConfig
from schemas.response import SuccessResponse
from schemas.ai_prediction_config import (
    AIPredictionConfigItem,
    AIPredictionConfigListResponse,
    UpdateAIPredictionConfigRequest,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin/ai-prediction-configs", tags=["管理员-AI预测配置管理"])


@router.get(
    "",
    response_model=SuccessResponse[AIPredictionConfigListResponse],
    status_code=status.HTTP_200_OK,
)
async def list_configs(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    stmt = select(AIPredictionConfig).order_by(AIPredictionConfig.updated_at.desc()).offset((page - 1) * limit).limit(limit)
    result = await session.execute(stmt)
    rows = result.scalars().all()
    count_stmt = select(AIPredictionConfig)
    count_result = await session.execute(count_stmt)
    total = len(count_result.scalars().all())
    items = [
        AIPredictionConfigItem(
            id=r.id,
            config_key=r.config_key,
            config_value=r.config_value,
            updated_at=r.updated_at.isoformat() if r.updated_at else "",
        )
        for r in rows
    ]
    return SuccessResponse(data=AIPredictionConfigListResponse(items=items, total=total, page=page, limit=limit))


@router.put(
    "/{config_id}",
    response_model=SuccessResponse[AIPredictionConfigItem],
    status_code=status.HTTP_200_OK,
)
async def update_config(
    config_id: int,
    request: UpdateAIPredictionConfigRequest,
    session: AsyncSession = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
):
    obj = await session.get(AIPredictionConfig, config_id)
    if not obj:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"success": False, "error": {"code": "NOT_FOUND", "message": "Configuration not found", "details": None}})
    obj.config_value = request.config_value
    await session.flush()
    await session.commit()
    
    # 检查是否修改了关键配置项，需要重新调度AI预测任务
    target_config_keys = [
        "free_ai_prediction_launch_time",
        "free_ai_prediction_count_per_release",
        "free_ai_prediction_interval"
    ]
    
    if obj.config_key in target_config_keys:
        logger.info(f"配置项 {obj.config_key} 已更新，正在重新调度免费AI预测任务...")
        try:
            # 异步调用重新调度任务
            from tasks.free_ai_prediction_tasks import schedule_free_ai_prediction_tasks
            schedule_free_ai_prediction_tasks.apply_async(priority=5)
            logger.info(f"成功重新调度免费AI预测任务")
        except Exception as e:
            logger.error(f"重新调度免费AI预测任务失败: {e}", exc_info=True)

    # 使用request.config_value直接创建响应，避免访问可能已失效的obj属性
    # 对于updated_at，我们使用当前时间，因为数据库会自动更新
    from datetime import datetime, timezone
    current_time = datetime.now(timezone.utc).isoformat()

    item = AIPredictionConfigItem(
        id=obj.id,
        config_key=obj.config_key,
        config_value=request.config_value,
        updated_at=current_time,
    )
    return SuccessResponse(data=item)
