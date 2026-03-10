"""
滑点配置模型模块

定义即时合约交易的滑点配置数据模型
"""
from datetime import datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import (
    CheckConstraint,
    DECIMAL,
    DateTime,
    Integer,
    String,
    Index,
)
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from models.base import BaseModel


class SlippageConfig(BaseModel):
    """
    滑点配置模型
    
    表示不同类型仓位的滑点规则配置
    
    字段:
        type: 仓位类型（0=普通仓位, 1=AI预测仓位）
        level: 档位（0, 1, ...）
        min_amount: 该档位的最小金额（包含）
        max_amount: 该档位的最大金额（不包含）
        slippage_ratio: 该档位的滑点比例（例如 0.001 表示 1/1000）
        additional_step_amount: 额外档位的步进金额
        additional_step_ratio: 额外档位的步进比例
        token_symbol: 金额的代币符号（如 TAKER, USDT）
        created_at: 创建时间
        updated_at: 更新时间
    """
    
    __tablename__ = "slippage_configs"
    
    # 仓位类型
    type: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        comment="仓位类型（0=普通仓位, 1=AI预测仓位）"
    )
    
    # 档位
    level: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        comment="档位（0, 1, ...）"
    )
    
    # 金额范围
    min_amount: Mapped[Decimal] = mapped_column(
        DECIMAL(20, 8),
        nullable=False,
        default=Decimal(0),
        comment="该档位的最小金额（包含）"
    )
    
    max_amount: Mapped[Optional[Decimal]] = mapped_column(
        DECIMAL(20, 8),
        nullable=True,
        comment="该档位的最大金额（不包含）"
    )
    
    # 滑点比例
    slippage_ratio: Mapped[Decimal] = mapped_column(
        DECIMAL(20, 10),
        nullable=False,
        default=Decimal(0),
        comment="该档位的滑点比例（例如 0.001 表示 1/1000）"
    )
    
    # 额外档位配置
    additional_step_amount: Mapped[Optional[Decimal]] = mapped_column(
        DECIMAL(20, 8),
        nullable=True,
        comment="额外档位的步进金额"
    )
    
    additional_step_ratio: Mapped[Optional[Decimal]] = mapped_column(
        DECIMAL(20, 10),
        nullable=True,
        comment="额外档位的步进比例"
    )
    
    # 代币符号
    token_symbol: Mapped[str] = mapped_column(
        String(10),
        nullable=False,
        default="TAKER",
        comment="金额的代币符号（如 TAKER, USDT）"
    )
    
    # 符号匹配模式
    symbol_pattern: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        default="[\s\S]*",
        comment="市场符号的正则表达式（默认[\s\S]*匹配所有）"
    )
    
    # 时间信息（继承自 BaseModel）
    # created_at: 创建时间
    # updated_at: 更新时间
    
    # 表级约束和索引
    __table_args__ = (
        # 复合索引：用于快速查询特定类型和档位的配置
        Index("idx_type_level", "type", "level"),
        # 检查约束：滑点比例必须大于等于 0
        CheckConstraint(
            "slippage_ratio >= 0",
            name="ck_slippage_ratio_non_negative"
        ),
        # 检查约束：额外步进金额必须大于 0（如果不为 NULL）
        CheckConstraint(
            "additional_step_amount IS NULL OR additional_step_amount > 0",
            name="ck_additional_step_amount_positive"
        ),
        # 检查约束：额外步进比例必须大于等于 0（如果不为 NULL）
        CheckConstraint(
            "additional_step_ratio IS NULL OR additional_step_ratio >= 0",
            name="ck_additional_step_ratio_non_negative"
        ),
    )
    
    def __repr__(self) -> str:
        """
        字符串表示
        
        Returns:
            str: 滑点配置的字符串表示
        """
        return (
            f"SlippageConfig(id={self.id!r}, "
            f"type={self.type!r}, "
            f"level={self.level!r}, "
            f"min_amount={self.min_amount!r}, "
            f"max_amount={self.max_amount!r}, "
            f"slippage_ratio={self.slippage_ratio!r})"
        )
