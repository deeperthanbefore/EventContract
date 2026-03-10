from decimal import Decimal
from typing import List

from pydantic import BaseModel, Field, field_validator


class FinancingProductResponse(BaseModel):
    id: int = Field(..., description="产品ID")
    name: str | None = Field(None, description="名称")
    period: int = Field(..., description="周期(天)")
    min_amount: str = Field(..., description="最小金额")
    max_amount: str = Field(..., description="最大金额")
    income_ratio: str = Field(..., description="日化收益率")
    expect_income: str = Field(..., description="预期收益")

    class Config:
        from_attributes = True

    @classmethod
    def from_model(cls, model):
        return cls(
            id=model.id,
            name=model.name,
            period=model.period,
            min_amount=str(model.min_amount),
            max_amount=str(model.max_amount),
            income_ratio=str(model.income_ratio),
            expect_income=str(getattr(model, "expect_income", "0")),
        )


class FinancingProductListResponse(BaseModel):
    total: int = Field(..., description="总数")
    items: List[FinancingProductResponse] = Field(default_factory=list, description="产品列表")


class JoinFinancingRequest(BaseModel):
    product_id: int = Field(..., description="理财产品ID")
    amount: str = Field(..., description="参与金额")

    @field_validator("amount")
    @classmethod
    def validate_amount(cls, v: str) -> str:
        Decimal(v)  # 验证可解析
        return v


class MemberFinancingRecordResponse(BaseModel):
    id: int = Field(..., description="记录ID")
    product_id: int = Field(..., description="理财产品ID")
    product_name: str | None = Field(None, description="理财产品名称")
    amount: str = Field(..., description="参与金额")
    period: int = Field(..., description="周期(天)")
    income_ratio: str = Field(..., description="日化收益率")
    output_day: int = Field(..., description="已产出天数")
    output_amount: str = Field(..., description="已产出金额")
    status: int = Field(..., description="状态 0->已结束; 1->产出中")
    created_at: str = Field(..., description="创建时间")
    updated_at: str = Field(..., description="更新时间")

    class Config:
        from_attributes = True

    @classmethod
    def from_model(cls, model, product_name: str | None = None):
        return cls(
            id=model.id,
            product_id=model.product_id if model.product_id is not None else 0,
            product_name=product_name,
            amount=str(model.amount),
            period=model.period,
            income_ratio=str(model.income_ratio),
            output_day=model.output_day // 3,
            output_amount=str(model.output_amount),
            status=model.status if model.status is not None else 0,
            created_at=model.created_at.isoformat(),
            updated_at=model.updated_at.isoformat(),
        )


class MemberFinancingListResponse(BaseModel):
    total: int = Field(..., description="总数")
    items: List[MemberFinancingRecordResponse] = Field(default_factory=list, description="记录列表")
