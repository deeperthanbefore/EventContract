from pydantic import BaseModel, Field
from typing import List, Optional


class AdminUserStatisticsItem(BaseModel):
    id: int = Field(...)
    user_id: int = Field(...)
    user_wallet_address: Optional[str] = Field(default=None)
    direct_count: int = Field(...)
    indirect_count: int = Field(...)
    team_count: int = Field(...)
    personal_value: str = Field(...)
    team_value: str = Field(...)
    recharge_count: int = Field(...)
    recharge_total_value: str = Field(...)
    withdraw_count: int = Field(...)
    withdraw_total_value: str = Field(...)
    order_count: int = Field(...)
    total_profit_loss: str = Field(...)


class AdminUserStatisticsListResponse(BaseModel):
    items: List[AdminUserStatisticsItem] = Field(default_factory=list)
    total: int = Field(...)
    page: int = Field(...)
    limit: int = Field(...)
