from pydantic import BaseModel, Field
from typing import List, Optional

class AdminPositionItem(BaseModel):
    id: int = Field(...)
    user_id: int = Field(...)
    user_wallet_address: Optional[str] = Field(default=None)
    direction: str = Field(...)
    open_price: str = Field(...)
    close_price: Optional[str] = Field(default=None)
    amount: str = Field(...)
    insurance_amount: str = Field(...)
    profit_loss: Optional[str] = Field(default=None)
    timeframe: str = Field(...)
    status: str = Field(...)
    type: int = Field(...)
    settlement_time: str = Field(...)
    created_at: str = Field(...)

class AdminPositionListResponse(BaseModel):
    items: List[AdminPositionItem] = Field(default_factory=list)
    total: int = Field(...)
    page: int = Field(...)
    limit: int = Field(...)
