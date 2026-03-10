from typing import List, Optional
from pydantic import BaseModel


class AdminUserPowerWalletItem(BaseModel):
    wallet_address: Optional[str]
    unilive_id: Optional[str]
    value: str
    level: int
    level_type: int
    effective_status: int


class AdminUserPowerWalletListResponse(BaseModel):
    items: List[AdminUserPowerWalletItem]
    total: int
    page: int
    limit: int

