"""
价格目标相关的 Pydantic Schema 定义

用于价格目标 API 的请求和响应数据验证
"""
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, Field, field_validator


class CreatePriceTargetRequest(BaseModel):
    """
    创建价格目标请求模型
    
    字段:
        symbol: 平台市场符号（如 BTC/TAKER）
        target_time: 目标时间（必须在未来，UTC 时区）
        target_price: 目标价格（必须大于 0）
    """
    
    symbol: str = Field(
        ...,
        description="平台市场符号（如 BTC/TAKER）",
        examples=["BTC/TAKER", "ETH/TAKER"],
        min_length=3,
        max_length=20
    )
    
    target_time: datetime = Field(
        ...,
        description="目标时间（必须在未来，UTC 时区）",
        examples=["2025-12-01T10:00:00Z"]
    )
    
    target_price: Decimal = Field(
        ...,
        description="目标价格（必须大于 0）",
        gt=0,
        decimal_places=8,
        examples=["95000.00", "3500.50"]
    )
    
    @field_validator("symbol")
    @classmethod
    def validate_symbol(cls, v: str) -> str:
        return v.upper()
    
    @field_validator("target_time")
    @classmethod
    def validate_target_time(cls, v: datetime) -> datetime:
        """
        验证目标时间必须在未来
        
        规则:
            - 目标时间必须大于当前时间
            - 确保时区感知（如果没有时区信息，假定为 UTC）
        """
        # 确保时区感知
        if v.tzinfo is None:
            v = v.replace(tzinfo=timezone.utc)
        
        now = datetime.now(timezone.utc)
        if v <= now:
            raise ValueError("目标时间必须在未来")
        
        return v


class UpdatePriceTargetRequest(BaseModel):
    """
    更新价格目标请求模型
    
    字段:
        target_time: 新的目标时间（可选，必须在未来）
        target_price: 新的目标价格（可选，必须大于 0）
    
    注意:
        - symbol 不可修改
        - 至少需要提供一个字段
        - 禁止修改已过期的目标
    """
    
    target_time: Optional[datetime] = Field(
        None,
        description="新的目标时间（必须在未来，UTC 时区）",
        examples=["2025-12-01T12:00:00Z"]
    )
    
    target_price: Optional[Decimal] = Field(
        None,
        description="新的目标价格（必须大于 0）",
        gt=0,
        decimal_places=8,
        examples=["96000.00", "3600.50"]
    )
    
    @field_validator("target_time")
    @classmethod
    def validate_target_time(cls, v: Optional[datetime]) -> Optional[datetime]:
        """
        验证目标时间必须在未来
        """
        if v is None:
            return v
        
        # 确保时区感知
        if v.tzinfo is None:
            v = v.replace(tzinfo=timezone.utc)
        
        now = datetime.now(timezone.utc)
        if v <= now:
            raise ValueError("目标时间必须在未来")
        
        return v
    
    def model_post_init(self, __context) -> None:
        """
        验证至少提供一个更新字段
        """
        if self.target_time is None and self.target_price is None:
            raise ValueError("至少需要提供 target_time 或 target_price 中的一个字段")


class PriceTargetResponse(BaseModel):
    """
    价格目标响应模型
    
    字段:
        id: 价格目标 ID
        symbol: 平台市场符号（如 BTC/TAKER）
        target_time: 目标时间（UTC 时区）
        target_price: 目标价格
        is_active: 是否活跃
        created_at: 创建时间（UTC 时区）
        updated_at: 更新时间（UTC 时区）
    """
    
    id: int = Field(..., description="价格目标 ID")
    symbol: str = Field(..., description="平台市场符号（如 BTC/TAKER）")
    target_time: datetime = Field(..., description="目标时间（UTC 时区）")
    target_price: str = Field(..., description="目标价格")
    is_active: bool = Field(..., description="是否活跃")
    created_at: datetime = Field(..., description="创建时间（UTC 时区）")
    updated_at: datetime = Field(..., description="更新时间（UTC 时区）")
    
    class Config:
        """Pydantic 配置"""
        from_attributes = True
        json_encoders = {
            datetime: lambda v: v.isoformat() if v else None,
        }
    
    @classmethod
    def from_price_target(cls, price_target) -> "PriceTargetResponse":
        """
        从 PriceTarget 模型创建响应对象
        
        Args:
            price_target: PriceTarget 模型实例
            
        Returns:
            PriceTargetResponse: 响应对象
        """
        return cls(
            id=price_target.id,
            symbol=price_target.symbol,
            target_time=price_target.target_time,
            target_price=str(price_target.target_price),
            is_active=price_target.is_active,
            created_at=price_target.created_at,
            updated_at=price_target.updated_at
        )


class PriceTargetListResponse(BaseModel):
    """
    价格目标列表响应模型
    
    字段:
        items: 价格目标列表
        total: 总数量
        page: 当前页码
        limit: 每页数量
    """
    
    items: list[PriceTargetResponse] = Field(
        default_factory=list,
        description="价格目标列表"
    )
    total: int = Field(..., description="总数量")
    page: int = Field(default=1, description="当前页码", ge=1)
    limit: int = Field(default=20, description="每页数量", ge=1, le=100)
    
    @classmethod
    def from_price_targets(
        cls,
        price_targets: list,
        total: int,
        page: int = 1,
        limit: int = 20
    ) -> "PriceTargetListResponse":
        """
        从 PriceTarget 模型列表创建响应对象
        
        Args:
            price_targets: PriceTarget 模型实例列表
            total: 总数量
            page: 当前页码
            limit: 每页数量
            
        Returns:
            PriceTargetListResponse: 响应对象
        """
        return cls(
            items=[PriceTargetResponse.from_price_target(pt) for pt in price_targets],
            total=total,
            page=page,
            limit=limit
        )
