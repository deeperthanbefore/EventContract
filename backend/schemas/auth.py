"""认证相关的 Pydantic Schema 定义"""

from pydantic import BaseModel, Field, field_validator
from typing import Optional
from datetime import datetime


class LoginRequest(BaseModel):
    """登录请求模型"""
    wallet_address: str = Field(..., min_length=42, max_length=42, description="钱包地址")
    signature: str = Field(..., min_length=132, max_length=132, description="签名")
    message: str = Field(..., max_length=500, description="签名消息")
    referrer_code: Optional[str] = Field(None, description="邀请码")
    
    @field_validator('wallet_address')
    @classmethod
    def validate_address(cls, v: str) -> str:
        """验证钱包地址格式"""
        if not v.startswith('0x'):
            raise ValueError('钱包地址必须以 0x 开头')
        return v.lower()


class NonceRequest(BaseModel):
    """获取登录 Nonce 请求模型"""
    wallet_address: str = Field(..., min_length=42, max_length=42, description="钱包地址")

    @field_validator('wallet_address')
    @classmethod
    def validate_address(cls, v: str) -> str:
        """验证钱包地址格式"""
        if not v.startswith('0x'):
            raise ValueError('钱包地址必须以 0x 开头')
        return v.lower()


class NonceResponse(BaseModel):
    """获取登录 Nonce 响应模型"""
    nonce: str = Field(..., description="用于签名的随机挑战")
    message: str = Field(..., description="需要签名的完整消息")
    expires_at: datetime = Field(..., description="挑战过期时间")


class TokenResponse(BaseModel):
    """Token 响应模型"""
    access_token: str = Field(..., description="JWT Token")
    token_type: str = Field(default="bearer", description="Token 类型")
    expires_in: int = Field(..., description="过期时间（秒）")


class UserInfo(BaseModel):
    """用户信息模型"""
    id: int = Field(..., description="用户ID")
    wallet_address: str = Field(..., description="钱包地址")
    user_level: int = Field(..., description="用户等级")
    referrer_id: Optional[int] = Field(None, description="邀请人ID")
    referrer_code: Optional[str] = Field(None, description="邀请码")
    created_at: datetime = Field(..., description="创建时间")
    updated_at: datetime = Field(..., description="更新时间")
    power_value: str = Field(default="0", description="算力钱包当前算力值")
    power_level: int = Field(default=0, description="算力等级")
    acceleration_quota: str = Field(default="0", description="剩余加速额度（USDT）")
    total_output: str = Field(default="0", description="TAKER 总产出")
    today_output: str = Field(default="0", description="TAKER 今日产出")
    release_frozen_balance: str = Field(default="0", description="可释放冻结余额（保险赔付来源）")
    
    class Config:
        from_attributes = True


class LoginResponse(BaseModel):
    """登录响应模型"""
    access_token: str = Field(..., description="JWT Token")
    token_type: str = Field(default="bearer", description="Token 类型")
    expires_in: int = Field(..., description="过期时间（秒）")
    user: UserInfo = Field(..., description="用户信息")
