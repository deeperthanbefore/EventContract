"""
滑点配置Schema模块

定义滑点配置的请求和响应数据结构
"""
from decimal import Decimal
from datetime import datetime
from typing import Optional, List

from pydantic import BaseModel, ConfigDict, Field


class SlippageConfigBase(BaseModel):
    """
    滑点配置基础Schema
    
    包含滑点配置的核心字段
    """
    model_config = ConfigDict(
        from_attributes=True,
        json_encoders={Decimal: str}
    )
    
    type: int = Field(..., description="仓位类型（0=普通仓位, 1=AI预测仓位）")
    level: int = Field(..., description="档位（0, 1, ...）")
    min_amount: Decimal = Field(..., description="该档位的最小金额（包含）")
    max_amount: Optional[Decimal] = Field(None, description="该档位的最大金额（不包含）")
    slippage_ratio: Decimal = Field(..., ge=0, description="该档位的滑点比例（例如 0.001 表示 1/1000）")
    additional_step_amount: Optional[Decimal] = Field(None, ge=0, description="额外档位的步进金额")
    additional_step_ratio: Optional[Decimal] = Field(None, ge=0, description="额外档位的步进比例")
    token_symbol: str = Field("TAKER", description="金额的代币符号（如 TAKER, USDT）")
    symbol_pattern: str = Field("[\s\S]*", description="市场符号的正则表达式（默认[\s\S]*匹配所有）")


class CreateSlippageConfigRequest(SlippageConfigBase):
    """
    创建滑点配置请求Schema
    """
    pass


class UpdateSlippageConfigRequest(SlippageConfigBase):
    """
    更新滑点配置请求Schema
    """
    pass


class SlippageConfigResponse(SlippageConfigBase):
    """
    滑点配置响应Schema
    """
    id: int = Field(..., description="滑点配置ID")
    created_at: datetime = Field(..., description="创建时间")
    updated_at: datetime = Field(..., description="更新时间")
    
    model_config = ConfigDict(
        from_attributes=True,
        json_encoders={
            datetime: lambda v: v.isoformat()
        }
    )


class SlippageConfigListResponse(BaseModel):
    """
    滑点配置列表响应Schema
    """
    items: List[SlippageConfigResponse] = Field(..., description="滑点配置列表")
    total: int = Field(..., description="总记录数")
    page: int = Field(..., description="当前页码")
    limit: int = Field(..., description="每页记录数")
    
    @classmethod
    def from_slippage_configs(
        cls,
        slippage_configs: List,
        total: int,
        page: int,
        limit: int
    ) -> "SlippageConfigListResponse":
        """
        从滑点配置列表创建响应
        
        Args:
            slippage_configs: 滑点配置列表
            total: 总记录数
            page: 当前页码
            limit: 每页记录数
            
        Returns:
            SlippageConfigListResponse: 滑点配置列表响应
        """
        return cls(
            items=[SlippageConfigResponse.model_validate(config) for config in slippage_configs],
            total=total,
            page=page,
            limit=limit
        )
