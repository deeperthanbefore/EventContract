"""
持仓模型模块

定义即时合约交易的持仓数据模型
"""
from datetime import datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import (
    CheckConstraint,
    DECIMAL,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from models.base import BaseModel


class Position(BaseModel):
    """
    持仓模型
    
    表示用户创建的合约交易持仓记录
    
    字段:
        user_id: 用户 ID（外键）
        symbol: 交易对符号（币安格式，如 BTCUSDT）
        direction: 交易方向（LONG=看涨, SHORT=看跌）
        open_price: 开仓价格
        close_price: 平仓价格（结算前为 NULL）
        amount: 持仓金额
        token_symbol: 持仓金额的代币符号（如 TAKER, USDT）
        timeframe: 时间周期（1m, 15m, 1h, 4h, 1d, 1w）
        status: 持仓状态（ACTIVE=活跃, PENDING_SETTLEMENT=待结算, SETTLED=已结算）
        settlement_time: 预定结算时间（下一个 K 线周期开始时间）
        settled_at: 实际结算完成时间
        profit_loss: 盈亏金额（结算前为 NULL）
        settlement_trigger: 结算触发方式（CELERY_TASK=延迟任务, SCAN_TASK=扫描任务）
    
    关系:
        user: 所属用户
        price_snapshots: 关联的价格快照记录
    """
    
    __tablename__ = "positions"
    
    # 用户关联
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="用户 ID"
    )
    
    # 交易对信息
    symbol: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        comment="交易对符号（如 BTC/TAKER、BTCUSDT、XAUUSD）"
    )
    
    # 交易方向
    direction: Mapped[str] = mapped_column(
        String(10),
        nullable=False,
        comment="交易方向（LONG=看涨, SHORT=看跌）"
    )
    
    # 价格信息
    open_price: Mapped[Decimal] = mapped_column(
        DECIMAL(20, 8),
        nullable=False,
        comment="开仓价格"
    )
    
    close_price: Mapped[Optional[Decimal]] = mapped_column(
        DECIMAL(20, 8),
        nullable=True,
        comment="平仓价格"
    )
    
    # 金额信息
    amount: Mapped[Decimal] = mapped_column(
        DECIMAL(20, 8),
        nullable=False,
        comment="持仓金额"
    )
    
    token_symbol: Mapped[str] = mapped_column(
        String(10),
        nullable=False,
        default="TAKER",
        comment="持仓金额的代币符号"
    )
    
    # 时间周期
    timeframe: Mapped[str] = mapped_column(
        String(5),
        nullable=False,
        comment="时间周期（1m, 15m, 1h, 4h, 1d, 1w）"
    )
    
    # 持仓状态
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="ACTIVE",
        comment="持仓状态（ACTIVE, PENDING_SETTLEMENT, SETTLED）"
    )
    
    # 仓位类型
    type: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
        comment="仓位类型（0=普通/事件合约仓位, 1=AI预测仓位）"
    )
    
    # AI预测参考
    ai_prediction_ref: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        default="",
        server_default="",
        comment="AI预测参考，存储预测结果中概率较大的那个"
    )
    
    # 时间信息（覆盖基类的 created_at，添加注释说明）
    # created_at 继承自 BaseModel，表示持仓创建时间
    
    settlement_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        comment="预定结算时间（下一个 K 线周期开始时间）"
    )
    
    settled_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="实际结算完成时间"
    )
    
    # 盈亏信息
    profit_loss: Mapped[Optional[Decimal]] = mapped_column(
        DECIMAL(20, 8),
        nullable=True,
        comment="盈亏金额"
    )

    # 结算触发方式
    settlement_trigger: Mapped[Optional[str]] = mapped_column(
        String(20),
        nullable=True,
        comment="结算触发方式（CELERY_TASK, SCAN_TASK）"
    )

    # 两次结算相关字段
    first_close_price: Mapped[Optional[Decimal]] = mapped_column(
        DECIMAL(20, 8),
        nullable=True,
        comment="第一次快速结算价格（Redis实时价格）"
    )

    first_settled_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="第一次结算时间"
    )

    final_close_price: Mapped[Optional[Decimal]] = mapped_column(
        DECIMAL(20, 8),
        nullable=True,
        comment="最终结算价格（K线close价）"
    )
    
    # 关系
    user: Mapped["User"] = relationship("User")
    
    # 表级约束和索引
    __table_args__ = (
        # 复合索引：用于查询用户的特定状态和类型持仓
        Index("idx_user_status_type", "user_id", "status", "type"),
        # 单列索引：用于查询待结算的持仓
        Index("idx_settlement_time", "settlement_time"),
        # 复合索引：用于扫描任务查询待结算持仓
        Index("idx_status_settlement", "status", "settlement_time"),
        # 检查约束：交易方向必须是 LONG 或 SHORT
        CheckConstraint(
            "direction IN ('LONG', 'SHORT')",
            name="ck_direction_valid"
        ),
        # 检查约束：持仓状态必须是有效值
        CheckConstraint(
            "status IN ('ACTIVE', 'PENDING_SETTLEMENT', 'SETTLED')",
            name="ck_status_valid"
        ),
        # 检查约束：持仓金额必须大于 0
        CheckConstraint("amount > 0", name="ck_amount_positive"),
        # 检查约束：开仓价格必须大于 0
        CheckConstraint("open_price > 0", name="ck_open_price_positive"),
        # 检查约束：平仓价格必须大于 0（如果不为 NULL）
        CheckConstraint("close_price IS NULL OR close_price > 0", name="ck_close_price_positive"),
    )
    
    def __repr__(self) -> str:
        """
        字符串表示
        
        Returns:
            str: 持仓的字符串表示
        """
        return (
            f"Position(id={self.id!r}, "
            f"user_id={self.user_id!r}, "
            f"symbol={self.symbol!r}, "
            f"direction={self.direction!r}, "
            f"amount={self.amount!r}, "
            f"status={self.status!r})"
        )
