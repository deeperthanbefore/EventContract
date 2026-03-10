from pydantic import BaseModel, Field
from typing import List, Optional


class AdminUserItem(BaseModel):
    id: int = Field(...)
    wallet_address: str = Field(...)
    user_level: int = Field(...)
    user_level_type: int = Field(...)
    referrer_code: Optional[str] = Field(default=None)
    referrer_wallet_address: Optional[str] = Field(default=None)
    unilive_id: Optional[str] = Field(default=None)
    insurance_balance: str = Field(...)
    insurance_switch: bool = Field(...)
    created_at: str = Field(...)


class AdminUserListResponse(BaseModel):
    items: List[AdminUserItem] = Field(default_factory=list)
    total: int = Field(...)
    page: int = Field(...)
    limit: int = Field(...)


class AdminUserBalanceItem(BaseModel):
    chain_id: int = Field(...)
    token_symbol: str = Field(...)
    token_address: Optional[str] = Field(default=None)
    balance: str = Field(...)
    frozen_balance: str = Field(...)
    available_balance: str = Field(...)


class AdminUserBalanceListResponse(BaseModel):
    items: List[AdminUserBalanceItem] = Field(default_factory=list)


class AdminUserInsuranceLogItem(BaseModel):
    id: int = Field(...)
    trade_type: int = Field(..., description="0->收入; 1->支出")
    trade_item: int = Field(...)
    value: str = Field(...)
    before_balance: str = Field(...)
    after_balance: str = Field(...)
    created_at: str = Field(...)


class AdminUserInsuranceLogListResponse(BaseModel):
    items: List[AdminUserInsuranceLogItem] = Field(default_factory=list)
    total: int = Field(...)
    page: int = Field(...)
    limit: int = Field(...)


class AdminUserBalanceAdjustmentRequest(BaseModel):
    token_symbol: str = Field(..., description="代币符号 (USDT/TAKER)")
    amount: str = Field(..., description="变更金额(正数增加, 负数减少)")
    remark: Optional[str] = Field(default=None, description="备注")


class AdminUserDepositRequest(BaseModel):
    token_symbol: str = Field(..., description="代币符号 (USDT/TAKER)")
    amount: str = Field(..., description="充值金额 (必须为正数)")
    tx_hash: str = Field(..., description="交易哈希")
    remark: Optional[str] = Field(default=None, description="备注")
