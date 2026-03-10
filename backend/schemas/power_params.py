from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, Field


class PowerParamsBase(BaseModel):
    """算力参数基础模型"""
    start_amount: Decimal = Field(..., description="开始金额")
    end_amount: Decimal = Field(..., description="结束金额")
    ratio: Decimal = Field(..., description="倍率")


class PowerParamsCreate(PowerParamsBase):
    """创建算力参数请求"""
    pass


class PowerParamsUpdate(BaseModel):
    """更新算力参数请求"""
    start_amount: Optional[Decimal] = Field(None, description="开始金额")
    end_amount: Optional[Decimal] = Field(None, description="结束金额")
    ratio: Optional[Decimal] = Field(None, description="倍率")


class PowerParamsResponse(PowerParamsBase):
    """算力参数响应"""
    id: int = Field(..., description="ID")
    updated_at: datetime = Field(..., description="更新时间")

    class Config:
        from_attributes = True


class PowerParamsListResponse(BaseModel):
    """算力参数列表响应"""
    total: int = Field(..., description="总记录数")
    items: List[PowerParamsResponse] = Field(..., description="数据列表")
