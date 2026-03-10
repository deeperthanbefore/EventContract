"""
价格目标模型模块

定义管理员配置的价格目标数据模型，用于价格引擎的混合价格计算
"""
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DECIMAL,
    DateTime,
    Index,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from models.base import BaseModel


class PriceTarget(BaseModel):
    """
    价格目标模型
    
    存储管理员配置的价格目标，用于价格引擎计算混合价格
    
    字段:
        symbol: 平台市场符号（如 BTC/TAKER）
        target_time: 目标时间（UTC 时区）
        target_price: 目标价格（TAKER 计价）
        is_active: 是否活跃（软删除标志）
    
    约束:
        - target_price 必须大于 0
        - 同一 symbol 和 target_time 的活跃目标只能有一个
    """
    
    __tablename__ = "price_targets"
    
    # 平台市场符号（如 BTC/TAKER）
    symbol: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        index=True,
        comment="平台市场符号（如 BTC/TAKER）"
    )
    
    # 目标时间（UTC 时区）
    target_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        comment="目标时间（UTC 时区）"
    )
    
    # 目标价格（TAKER 计价）
    target_price: Mapped[Decimal] = mapped_column(
        DECIMAL(20, 8),
        nullable=False,
        comment="目标价格（TAKER 计价）"
    )
    
    # 是否活跃（软删除标志）
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
        comment="是否活跃（软删除标志）"
    )
    
    # 表级约束和索引
    __table_args__ = (
        # 复合索引：用于按交易对、目标时间和活跃状态查询
        Index("idx_symbol_target_time_active", "symbol", "target_time", "is_active"),
        # 检查约束：目标价格必须大于 0
        CheckConstraint("target_price > 0", name="ck_target_price_positive"),
        # 唯一约束：同一 symbol 和 target_time 的活跃目标只能有一个
        # 使用部分唯一索引（仅对 is_active=true 的记录生效）
        Index(
            "uq_symbol_target_time_active",
            "symbol",
            "target_time",
            unique=True,
            postgresql_where=(is_active == True)
        ),
    )
    
    def __repr__(self) -> str:
        """
        字符串表示
        
        Returns:
            str: 价格目标的字符串表示
        """
        return (
            f"PriceTarget(id={self.id!r}, "
            f"symbol={self.symbol!r}, "
            f"target_time={self.target_time!r}, "
            f"target_price={self.target_price!r}, "
            f"is_active={self.is_active!r})"
        )
