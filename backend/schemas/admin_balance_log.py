from typing import List, Optional
from datetime import datetime
from pydantic import BaseModel, Field
from schemas.response import PaginationResponse

class AdminBalanceLogItem(BaseModel):
    id: int
    user_id: int
    unilive_id: Optional[str] = Field(None, description="UniLive ID")
    wallet_address: str
    token_symbol: str
    trade_type: int = Field(..., description="交易类型: 0->收入; 1->支出")
    trade_item: int = Field(..., description="交易项目")
    title: Optional[str] = Field(None, description="标题")
    note: Optional[str] = Field(None, description="备注")
    value: str
    before_balance: str
    after_balance: str
    created_at: datetime

    class Config:
        from_attributes = True

class AdminBalanceLogListResponse(PaginationResponse[AdminBalanceLogItem]):
    pass
