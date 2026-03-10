from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, Field


class TeamLevelParamsBase(BaseModel):
    level: int = Field(..., description="等级")
    requisite: str = Field(..., description="升级条件，逗号分隔")
    reward_ratio: Decimal = Field(..., description="奖励比例系数")


class TeamLevelParamsUpdate(BaseModel):
    requisite: Optional[str] = Field(None, description="升级条件，逗号分隔")
    reward_ratio: Optional[Decimal] = Field(None, description="奖励比例系数")


class TeamLevelParamsResponse(TeamLevelParamsBase):
    id: int = Field(..., description="ID")
    updated_at: datetime = Field(..., description="更新时间")

    class Config:
        from_attributes = True


class TeamLevelParamsListResponse(BaseModel):
    total: int = Field(..., description="总记录数")
    items: List[TeamLevelParamsResponse] = Field(..., description="数据列表")
