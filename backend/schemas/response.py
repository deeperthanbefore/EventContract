"""统一响应格式的 Pydantic Schema 定义"""

from pydantic import BaseModel, Field
from typing import Generic, TypeVar, Optional, List


T = TypeVar('T')


class SuccessResponse(BaseModel, Generic[T]):
    """成功响应模型（泛型）"""
    success: bool = Field(default=True, description="是否成功")
    data: T = Field(..., description="响应数据")


class PaginationResponse(BaseModel, Generic[T]):
    """分页响应数据模型"""
    total: int = Field(..., description="总数量")
    page: int = Field(..., description="当前页码")
    page_size: int = Field(..., description="每页数量")
    items: List[T] = Field(..., description="列表数据")


class ErrorDetail(BaseModel):
    """错误详情模型"""
    code: str = Field(..., description="错误代码")
    message: str = Field(..., description="错误消息")
    details: Optional[dict] = Field(None, description="错误详细信息")


class ErrorResponse(BaseModel):
    """错误响应模型"""
    success: bool = Field(default=False, description="是否成功")
    error: ErrorDetail = Field(..., description="错误详情")


class ErrorCode:
    """错误代码常量定义"""
    
    # 认证相关错误
    INVALID_SIGNATURE = "AUTH_001"
    INVALID_TOKEN = "AUTH_002"
    TOKEN_EXPIRED = "AUTH_003"
    INVALID_WALLET_ADDRESS = "AUTH_004"
    INVALID_NONCE = "AUTH_005"
    
    # 用户相关错误
    USER_NOT_FOUND = "USER_001"
    INVALID_REFERRER = "USER_002"
    
    # 持仓相关错误
    INSUFFICIENT_BALANCE = "POSITION_001"
    INVALID_TIMEFRAME = "POSITION_002"
    INVALID_SYMBOL = "POSITION_003"
    INVALID_AMOUNT = "POSITION_004"
    POSITION_NOT_FOUND = "POSITION_005"
    POSITION_ALREADY_SETTLED = "POSITION_006"
    MARKET_NOT_OPEN = "POSITION_007"
    POSITION_API_UNAVAILABLE = "POSITION_008"
    
    # 外部服务错误
    BINANCE_API_ERROR = "EXTERNAL_001"
    PRICE_DATA_UNAVAILABLE = "EXTERNAL_002"
    
    # 系统相关错误
    DATABASE_ERROR = "SYS_001"
    RATE_LIMIT_EXCEEDED = "SYS_002"
    REGISTRATION_IP_BLOCKED = "SYS_003"
    PARAM_ERROR = "SYS_004"
    INTERNAL_ERROR = "SYS_999"
