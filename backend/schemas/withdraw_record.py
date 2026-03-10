from pydantic import BaseModel, Field
from typing import List, Optional


class AdminWithdrawRecordItem(BaseModel):
    id: int = Field(...)
    user_id: int = Field(...)
    user_wallet_address: Optional[str] = Field(default=None)
    unilive_id: Optional[str] = Field(default=None, description="unilive_id")
    address: str = Field(..., description="提现地址")
    token_symbol: str = Field(default="USDT", description="币种")
    value: str = Field(...)
    poundage: str = Field(...)
    actual_value: str = Field(...)
    audit_status: int | None = Field(default=None)
    failed_reason: Optional[str] = Field(default=None)
    arrived_time: Optional[str] = Field(default=None)
    created_at: str = Field(...)


class AdminWithdrawRecordListResponse(BaseModel):
    items: List[AdminWithdrawRecordItem] = Field(default_factory=list)
    total: int = Field(...)
    page: int = Field(...)
    limit: int = Field(...)


class AuditWithdrawRequest(BaseModel):
    id: int = Field(..., description="提现记录ID")
    audit_status: int = Field(..., description="审核状态: 1->通过; 2->未通过")
    reject_reason: Optional[str] = Field(default=None, description="拒绝原因")
    tx_hash: Optional[str] = Field(default=None, description="审核通过时的交易哈希")
