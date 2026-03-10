"""
AI预测特权购买记录模型模块

定义用户购买AI预测特权的记录数据模型
"""
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import ForeignKey, Integer, String, DECIMAL, DateTime, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship

from models.base import BaseModel
from models.user import User


class AIPredictionPrivilegePurchase(BaseModel):
    """
    AI预测特权购买记录模型
    
    表示用户购买AI预测特权的记录，包含购买金额、代币符号、购买时间和用户时区等信息
    
    字段:
        user_id: 用户ID（外键）
        amount: 购买金额
        token_symbol: 代币符号
        purchase_time: 购买时间（UTC）
        timezone: 用户购买时的时区
        created_at: 创建时间
        updated_at: 更新时间
    
    关系:
        user: 所属用户
    """

    __tablename__ = "ai_prediction_privilege_purchases"

    # 用户关联
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="用户ID"
    )

    # 购买金额
    amount: Mapped[Decimal] = mapped_column(
        DECIMAL(36, 18),
        nullable=False,
        comment="购买金额"
    )

    # 代币符号
    token_symbol: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        comment="代币符号"
    )

    # 购买时间（UTC）
    purchase_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        comment="购买时间（UTC）"
    )

    # 用户时区
    timezone: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="Asia/Shanghai",
        comment="用户购买时的时区"
    )

    # 关系定义
    user: Mapped["User"] = relationship(
        "User",
        backref="ai_prediction_purchases"
    )

    # 表级索引
    __table_args__ = (
        Index("idx_user_id", "user_id"),
        Index("idx_purchase_time", "purchase_time"),
        Index("idx_user_timezone", "user_id", "timezone"),
    )

    def __repr__(self) -> str:
        """
        字符串表示
        
        Returns:
            str: AI预测特权购买记录的字符串表示
        """
        return (
            f"AIPredictionPrivilegePurchase(id={self.id!r}, "
            f"user_id={self.user_id!r}, "
            f"amount={self.amount!r}, "
            f"token_symbol={self.token_symbol!r}, "
            f"purchase_time={self.purchase_time!r}, "
            f"timezone={self.timezone!r})"
        )
