from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime


class AdminInvestmentItem(BaseModel):
    wallet_address: str = Field(...)
    unilive_id: Optional[str] = Field(None)
    amount: str = Field(...)
    usdt_quantity: str = Field(...)
    token_quantity: str = Field(...)
    power_ratio: str = Field(...)
    power_value: str = Field(...)
    hash: Optional[str] = Field(default=None)
    source_type: Optional[str] = Field(default=None)
    created_at: datetime = Field(...)


class AdminInvestmentListResponse(BaseModel):
    items: List[AdminInvestmentItem] = Field(default_factory=list)
    total: int = Field(...)
    page: int = Field(...)
    limit: int = Field(...)
