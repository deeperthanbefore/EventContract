"""AI预测相关的 Pydantic Schema 定义"""

from pydantic import BaseModel, Field
from typing import Optional


class PrivilegePrice(BaseModel):
    """
    特权价格配置模型
    """
    amount: float = Field(..., description="特权价格金额")
    token_symbol: str = Field(..., description="支付代币符号（如TAKER）")
    
    class Config:
        json_schema_extra = {
            "example": {
                "amount": 18,
                "token_symbol": "TAKER"
            }
        }


class AIPrivilegeConfigResponse(BaseModel):
    """
    AI预测特权配置响应模型
    
    包含AI预测特权相关的配置参数
    """
    privilege_price: Optional[PrivilegePrice] = Field(None, description="特权价格配置")
    daily_purchase_limit: Optional[int] = Field(None, description="每日购买上限")
    privilege_prediction_count: Optional[int] = Field(None, description="每次购买获得的特权预测次数")
    
    class Config:
        json_schema_extra = {
            "example": {
                "privilege_price": {
                    "amount": 18,
                    "token_symbol": "TAKER"
                },
                "daily_purchase_limit": 1,
                "privilege_prediction_count": 30
            }
        }
