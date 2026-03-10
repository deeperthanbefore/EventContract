from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, Field


class PowerReleaseParamsBase(BaseModel):
    start_amount: Decimal = Field(..., description="开始金额")
    end_amount: Decimal = Field(..., description="结束金额")
    ratio: Decimal = Field(..., description="释放比例")


class PowerReleaseParamsCreate(PowerReleaseParamsBase):
    pass


class PowerReleaseParamsUpdate(BaseModel):
    start_amount: Optional[Decimal] = Field(None, description="开始金额")
    end_amount: Optional[Decimal] = Field(None, description="结束金额")
    ratio: Optional[Decimal] = Field(None, description="释放比例")


class PowerReleaseParamsResponse(PowerReleaseParamsBase):
    id: int = Field(..., description="ID")
    updated_at: datetime = Field(..., description="更新时间")

    class Config:
        from_attributes = True


class PowerReleaseParamsListResponse(BaseModel):
    total: int = Field(..., description="总记录数")
    items: List[PowerReleaseParamsResponse] = Field(..., description="数据列表")

