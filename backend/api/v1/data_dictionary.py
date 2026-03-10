from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from api.deps import get_db
from models.data_dictionary import DataDictionary
from schemas.response import SuccessResponse, ErrorCode

router = APIRouter(prefix="/data-dictionary", tags=["数据字典"])


@router.get(
    "",
    response_model=SuccessResponse[list[dict]],
    status_code=status.HTTP_200_OK,
    summary="获取数据字典列表",
    description="查询数据字典列表（无需登录）",
)
async def list_data_dictionary(
    session: AsyncSession = Depends(get_db),
):
    try:
        result = await session.execute(
            select(DataDictionary)
            .where(DataDictionary.show_status == 1)
            .order_by(DataDictionary.id.desc())
        )
        items = result.scalars().all()

        data_items = [
            {
                "name": item.name,
                "value": item.value,
                "comment": item.comment
            }
            for item in items
        ]

        return SuccessResponse(data=data_items)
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

