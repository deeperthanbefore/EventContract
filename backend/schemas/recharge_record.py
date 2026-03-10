from pydantic import BaseModel, Field
from typing import List


class AdminRechargeRecordItem(BaseModel):
    id: int = Field(...)
    user_id: int = Field(...)
    user_wallet_address: str | None = Field(default=None)
    unilive_id: str | None = Field(default=None)
    from_address: str | None = Field(default=None)
    to_address: str | None = Field(default=None)
    token_symbol: str | None = Field(default=None)
    value: str = Field(...)
    hash: str | None = Field(default=None)
    created_at: str = Field(...)


class AdminRechargeRecordListResponse(BaseModel):
    items: List[AdminRechargeRecordItem] = Field(default_factory=list)
    total: int = Field(...)
    page: int = Field(...)
    limit: int = Field(...)
