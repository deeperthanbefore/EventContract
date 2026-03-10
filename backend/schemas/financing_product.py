from pydantic import BaseModel, Field
from typing import List, Optional


class AdminFinancingProductItem(BaseModel):
    id: int = Field(...)
    name: str = Field(...)
    period: int = Field(..., description="周期(天)")
    min_amount: str = Field(..., description="最小金额")
    max_amount: str = Field(..., description="最大金额")
    income_ratio: str = Field(..., description="日化收益率")
    updated_at: str = Field(..., description="更新时间 ISO 字符串")


class AdminFinancingProductListResponse(BaseModel):
    items: List[AdminFinancingProductItem] = Field(default_factory=list)
    total: int = Field(...)
    page: int = Field(...)
    limit: int = Field(...)


class CreateFinancingProductRequest(BaseModel):
    name: str = Field(...)
    period: int = Field(...)
    min_amount: str = Field(...)
    max_amount: str = Field(...)
    income_ratio: str = Field(...)


class UpdateFinancingProductRequest(BaseModel):
    name: Optional[str] = Field(default=None)
    period: Optional[int] = Field(default=None)
    min_amount: Optional[str] = Field(default=None)
    max_amount: Optional[str] = Field(default=None)
    income_ratio: Optional[str] = Field(default=None)

