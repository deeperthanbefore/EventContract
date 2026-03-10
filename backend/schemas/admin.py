"""管理员相关的 Pydantic Schema 定义"""

from pydantic import BaseModel, ConfigDict, Field, field_validator
from datetime import datetime


class AdminNonceRequest(BaseModel):
    """管理员获取 Nonce 请求模型"""
    wallet_address: str = Field(
        ...,
        min_length=42,
        max_length=42,
        description="钱包地址"
    )
    
    @field_validator('wallet_address')
    @classmethod
    def validate_address(cls, v: str) -> str:
        """验证钱包地址格式"""
        if not v.startswith('0x'):
            raise ValueError('钱包地址必须以 0x 开头')
        return v.lower()


class AdminNonceResponse(BaseModel):
    """管理员 Nonce 响应模型"""
    nonce: str = Field(..., description="用于签名的随机数")
    message: str = Field(..., description="需要签名的完整消息")


class AdminLoginRequest(BaseModel):
    """管理员登录请求模型"""
    wallet_address: str = Field(
        ...,
        min_length=42,
        max_length=42,
        description="钱包地址"
    )
    signature: str = Field(
        ...,
        min_length=132,
        max_length=132,
        description="签名"
    )
    message: str = Field(
        ...,
        max_length=500,
        description="签名消息"
    )
    
    @field_validator('wallet_address')
    @classmethod
    def validate_address(cls, v: str) -> str:
        """验证钱包地址格式"""
        if not v.startswith('0x'):
            raise ValueError('钱包地址必须以 0x 开头')
        return v.lower()


class AdminLoginResponse(BaseModel):
    """管理员登录响应模型"""
    access_token: str = Field(..., description="JWT Token")
    token_type: str = Field(default="bearer", description="Token 类型")
    expires_in: int = Field(..., description="过期时间（秒）")
    admin: "AdminInfo" = Field(..., description="管理员信息")


class AdminInfo(BaseModel):
    """管理员信息模型"""
    model_config = ConfigDict(from_attributes=True)
    
    id: int = Field(..., description="管理员ID")
    wallet_address: str = Field(..., description="钱包地址")
    is_active: bool = Field(..., description="是否活跃")
    created_at: datetime = Field(..., description="创建时间")
    updated_at: datetime = Field(..., description="更新时间")


class AdminTokenRefreshRequest(BaseModel):
    """管理员 Token 刷新请求模型"""
    pass  # 使用 Authorization header 中的 token


class AdminTokenRefreshResponse(BaseModel):
    """管理员 Token 刷新响应模型"""
    access_token: str = Field(..., description="新的 JWT Token")
    token_type: str = Field(default="bearer", description="Token 类型")
    expires_in: int = Field(..., description="过期时间（秒）")


# 更新 AdminLoginResponse 的前向引用
AdminLoginResponse.model_rebuild()
