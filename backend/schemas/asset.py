"""资产相关的 Pydantic Schema 定义"""

from pydantic import BaseModel, Field, computed_field
from typing import List, Optional
from decimal import Decimal
from decimal import Decimal


class AssetResponse(BaseModel):
    """单个资产响应模型"""
    
    chain_id: int = Field(
        ...,
        description="链 ID (0=平台内部, 1=Ethereum, 56=BSC, 137=Polygon, 42161=Arbitrum, 10=Optimism)"
    )
    token_symbol: str = Field(
        ...,
        description="代币符号 (如 TAKER, USDT, ETH)",
        max_length=20
    )
    token_address: Optional[str] = Field(
        None,
        description="代币合约地址 (平台币为 null, native token 为 0x0)",
        max_length=42
    )
    balance: str = Field(
        ...,
        description="总余额 (字符串格式，保持精度)"
    )
    frozen_balance: str = Field(
        ...,
        description="冻结余额 (字符串格式，保持精度)"
    )
    available_balance: str = Field(
        ...,
        description="可用余额 (字符串格式，保持精度)"
    )
    balance_usdt: str = Field(
        ...,
        description="折合 USDT 价值 (字符串格式，保持精度)"
    )
    icon: str = Field(
        ...,
        description="代币图标 URL"
    )
    current_price: float = Field(
        ...,
        description="当前价格 (USD)",
        ge=0
    )
    price_change_24h: float = Field(
        ...,
        description="24小时价格变化百分比"
    )
    
    class Config:
        from_attributes = True
        json_schema_extra = {
            "example": {
                "chain_id": 0,
                "token_symbol": "TAKER",
                "token_address": None,
                "balance": "1000.500000000000000000",
                "frozen_balance": "0.000000000000000000",
                "available_balance": "1000.500000000000000000",
                "balance_usdt": "1000.50",
                "icon": "https://tse3.mm.bing.net/th/id/OIP.nwxRXqvWlNS1Hs2_GP4bowHaHa",
                "current_price": 1.0,
                "price_change_24h": 0.0
            }
        }


class UserAssetsResponse(BaseModel):
    """用户资产列表响应模型"""
    
    total_balance_usdt: str = Field(
        ...,
        description="总资产折合 USDT (字符串格式，保持精度)"
    )
    assets: List[AssetResponse] = Field(
        ...,
        description="资产列表"
    )
    
    class Config:
        from_attributes = True
        json_schema_extra = {
            "example": {
                "total_balance_usdt": "1500.75",
                "assets": [
                    {
                        "chain_id": 0,
                        "token_symbol": "TAKER",
                        "token_address": None,
                        "balance": "1000.500000000000000000",
                        "frozen_balance": "0.000000000000000000",
                        "available_balance": "1000.500000000000000000",
                        "balance_usdt": "1000.50",
                        "icon": "https://tse3.mm.bing.net/th/id/OIP.nwxRXqvWlNS1Hs2_GP4bowHaHa",
                        "current_price": 1.0,
                        "price_change_24h": 0.0
                    }
                ]
            }
        }


class UserAccelerationQuotaLogItem(BaseModel):
    """用户加速配额日志项"""
    trade_type: int = Field(..., description="交易类型: 0->收入; 1->支出")
    trade_item: int = Field(..., description="交易项目")
    value: str = Field(..., description="变动金额")
    title: str = Field(..., description="标题")
    created_at: str = Field(..., description="创建时间")

    class Config:
        from_attributes = True


class UserAccelerationQuotaLogListResponse(BaseModel):
    """用户加速配额日志列表响应"""
    total: int = Field(..., description="总记录数")
    items: List[UserAccelerationQuotaLogItem] = Field(..., description="日志列表")



class FlashSwapRequest(BaseModel):
    swap_type: int = Field(..., description="兑换类型: 0->USDT到平台币, 1->平台币到USDT")
    quantity: str = Field(..., description="兑换数量，字符串以保持精度")

    @computed_field
    def quantity_decimal(self) -> Decimal:  # type: ignore[override]
        return Decimal(self.quantity)


class WithdrawApplyRequest(BaseModel):
    quantity: str = Field(..., description="提现数量，字符串以保持精度")
    token_symbol: str = Field(default="USDT", description="提币币种: USDT 或 TAKER")

    @computed_field
    def quantity_decimal(self) -> Decimal:  # type: ignore[override]
        return Decimal(self.quantity)

class RechargeCallbackRequest(BaseModel):
    user_id: str = Field(..., description="用户 ID")
    hash: str = Field(..., description="充值交易哈希")
    amount: str = Field(..., description="充值数量，字符串以保持精度")
    from_address: str = Field(..., description="充值来源地址")
    to_address: str = Field(..., description="充值目标地址")
    token_symbol: str = Field(..., description="充值代币符号")
    password: str = Field(..., description="密码，用于验证交易")

    @computed_field
    def amount_decimal(self) -> Decimal:  # type: ignore[override]
        return Decimal(self.amount)
