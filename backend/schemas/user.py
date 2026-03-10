"""用户相关的 Pydantic Schema 定义"""

from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime


class ReferralLinkResponse(BaseModel):
    """邀请链接响应模型"""
    user_id: int = Field(..., description="用户ID")
    referral_code: str = Field(..., description="邀请码（即用户ID）")


class ReferralUser(BaseModel):
    """被邀请用户信息模型"""
    id: int = Field(..., description="用户ID")
    wallet_address: str = Field(..., description="钱包地址")
    user_level: int = Field(..., description="用户等级")
    created_at: datetime = Field(..., description="创建时间")
    
    class Config:
        from_attributes = True


class ReferralListResponse(BaseModel):
    """邀请列表响应模型（包含分页信息）"""
    total: int = Field(..., description="总数")
    page: int = Field(..., description="当前页码")
    page_size: int = Field(..., description="每页数量")
    items: List[ReferralUser] = Field(..., description="邀请用户列表")

class RechargeAddressResponse(BaseModel):
    """充值地址响应模型"""
    recharge_address: str = Field(..., description="充值地址")


class UserInvestmentItem(BaseModel):
    """用户投资记录项模型"""
    amount: str = Field(..., description="金额")
    usdt_quantity: str = Field(..., description="USDT数量")
    token_quantity: str = Field(..., description="token数量")
    power_ratio: str = Field(..., description="算力倍率")
    power_value: str = Field(..., description="算力值")
    type: int = Field(..., description="类型: 0->有hash表示正常投资; 1->无hash表示保险赔付进入理财")
    created_at: datetime = Field(..., description="创建时间")

    class Config:
        from_attributes = True


class UserInvestmentListResponse(BaseModel):
    """用户投资列表响应模型"""
    total: int = Field(..., description="总数")
    page: int = Field(..., description="当前页码")
    page_size: int = Field(..., description="每页数量")
    items: List[UserInvestmentItem] = Field(..., description="投资记录列表")


class UserBalanceLogItem(BaseModel):
    """用户余额日志记录项模型"""
    token_symbol: str = Field(..., description="代币符号")
    trade_type: int = Field(..., description="交易类型")
    trade_item: int = Field(..., description="交易项目")
    value: str = Field(..., description="交易金额")
    title: str = Field(..., description="交易标题")
    created_at: datetime = Field(..., description="创建时间")

    class Config:
        from_attributes = True


class UserBalanceLogListResponse(BaseModel):
    """用户余额日志列表响应模型"""
    total: int = Field(..., description="总数")
    page: int = Field(..., description="当前页码")
    page_size: int = Field(..., description="每页数量")
    items: List[UserBalanceLogItem] = Field(..., description="余额日志记录列表")


class PurchasePayAmountResponse(BaseModel):
    """申购支付金额响应模型"""
    unx_amount: str = Field(..., description="UNX 支付数量")
    usdt_amount: str = Field(..., description="USDT 支付金额")
    amount_to_wei: str = Field(..., description="总金额 (wei)")
    unx_amount_to_wei: str = Field(..., description="UNX 金额 (wei)")
    usdt_amount_to_wei: str = Field(..., description="USDT 金额 (wei)")
    seed: str = Field(..., description="随机因子（防重放）")
    r: str = Field(..., description="签名 r")
    s: str = Field(..., description="签名 s")
    v: int = Field(..., description="签名 v")


class AddUserRequest(BaseModel):
    """手动添加用户请求模型"""
    token: str = Field(..., description="第三方 token，用于获取 user_id")
    address: str = Field(..., description="钱包地址")


class CheckBindRequest(BaseModel):
    """检查绑定请求模型"""
    token: str = Field(..., description="第三方 token，用于获取 user_id")


class AddUserResponse(BaseModel):
    """手动添加用户响应模型"""
    uid: int = Field(..., description="外部用户 UID")
    wallet_address: str = Field(..., description="钱包地址")
    access_token: str = Field(..., description="JWT Token")
    token_type: str = Field(default="bearer", description="Token 类型")
    expires_in: int = Field(..., description="过期时间（秒）")


class ExternalRelationItem(BaseModel):
    """单条记录：uid 必填，parent_uid 可选"""
    uid: int = Field(..., description="uid")
    parent_uid: Optional[int] = Field(None, description="父级 uid（可选，传了则绑定关系，不传则仅添加 uid）")


class ExternalRelationRequest(BaseModel):
    """批量添加上下级关系请求"""
    relations: List[ExternalRelationItem] = Field(..., description="关系列表，最多 500 条")


class ExternalRelationResult(BaseModel):
    """单条关系处理结果"""
    uid: int = Field(..., description="子级 uid")
    parent_uid: Optional[int] = Field(None, description="父级 uid")
    status: str = Field(..., description="处理结果：ok / error")
    message: Optional[str] = Field(None, description="失败原因")


class ExternalRelationResponse(BaseModel):
    """批量添加上下级关系响应"""
    total: int = Field(..., description="总条数")
    succeeded: int = Field(..., description="成功条数")
    failed: int = Field(..., description="失败条数")
    results: List[ExternalRelationResult] = Field(..., description="每条处理结果")

class ManualInvestmentRequest(BaseModel):
    """手动添加投资请求模型"""
    uid: int = Field(..., description="外部用户 UID")
    amount: str = Field(..., description="投资总金额")
    password: str = Field(..., description="操作密码")

class JoinInvestmentRequest(BaseModel):
    """参与投资请求模型"""
    amount: str = Field(..., description="申购总金额")