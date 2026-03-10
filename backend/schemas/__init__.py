"""Pydantic schemas for request/response validation."""

from .auth import (
    LoginRequest,
    TokenResponse,
    UserInfo,
    LoginResponse,
)
from .user import (
    ReferralLinkResponse,
    ReferralUser,
    ReferralListResponse,
    UserInvestmentItem,
    UserInvestmentListResponse,
    UserBalanceLogItem,
    UserBalanceLogListResponse,
)
from .asset import (
    AssetResponse,
    UserAssetsResponse,
)
from .response import (
    SuccessResponse,
    ErrorResponse,
    ErrorDetail,
    ErrorCode,
)
from .price_target import (
    CreatePriceTargetRequest,
    UpdatePriceTargetRequest,
    PriceTargetResponse,
    PriceTargetListResponse,
)
from .ai_prediction import (
    PrivilegePrice,
    AIPrivilegeConfigResponse,
)

__all__ = [
    # Auth schemas
    "LoginRequest",
    "TokenResponse",
    "UserInfo",
    "LoginResponse",
    # User schemas
    "ReferralLinkResponse",
    "ReferralUser",
    "ReferralListResponse",
    "UserInvestmentItem",
    "UserInvestmentListResponse",
    "UserBalanceLogItem",
    "UserBalanceLogListResponse",
    # Asset schemas
    "AssetResponse",
    "UserAssetsResponse",
    # Response schemas
    "SuccessResponse",
    "ErrorResponse",
    "ErrorDetail",
    "ErrorCode",
    # Price target schemas
    "CreatePriceTargetRequest",
    "UpdatePriceTargetRequest",
    "PriceTargetResponse",
    "PriceTargetListResponse",
    # AI Prediction schemas
    "PrivilegePrice",
    "AIPrivilegeConfigResponse",
]
