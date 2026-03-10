from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, Field


class PowerLevelParamsBase(BaseModel):
    level: int = Field(..., description="等级")
    requisite_one: str = Field(..., description="升级条件1")
    requisite_two: str = Field(..., description="升级条件2")
    requisite_three: str = Field(..., description="升级条件3")
    reward_ratio: Decimal = Field(..., description="奖励比例系数")


class PowerLevelParamsUpdate(BaseModel):
    level: Optional[int] = Field(None, description="等级")
    requisite_one: Optional[str] = Field(None, description="升级条件1")
    requisite_two: Optional[str] = Field(None, description="升级条件2")
    requisite_three: Optional[str] = Field(None, description="升级条件3")
    reward_ratio: Optional[Decimal] = Field(None, description="奖励比例系数")


class PowerLevelParamsResponse(PowerLevelParamsBase):
    id: int = Field(..., description="ID")
    updated_at: datetime = Field(..., description="更新时间")

    class Config:
        from_attributes = True


class PowerLevelParamsListResponse(BaseModel):
    total: int = Field(..., description="总记录数")
    items: List[PowerLevelParamsResponse] = Field(..., description="数据列表")

