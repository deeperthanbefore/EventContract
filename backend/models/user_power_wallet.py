"""
用户算力钱包模型模块
"""
from decimal import Decimal

from sqlalchemy import Integer, DECIMAL
from sqlalchemy.orm import Mapped, mapped_column

from models.base import BaseModel


class UserPowerWallet(BaseModel):
    __tablename__ = "user_power_wallet"

    user_id: Mapped[int] = mapped_column(Integer,
        nullable=True,
        index=True,
        comment="用户 ID"
    )
        
    value: Mapped[Decimal] = mapped_column(
        DECIMAL(36, 18),
        nullable=True,
        default=Decimal("0"),
        comment="算力值"
    )

    level: Mapped[int] = mapped_column(
        Integer,
        nullable=True,
        default=0,
        comment="算力等级(0-9)"
    )

    # 算力级别类型（0->自动; 1->手动）
    level_type: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        comment="算力级别类型（0->自动; 1->手动）"
    )

    effective_status: Mapped[int] = mapped_column(
        Integer,
        nullable=True,
        default=0,
        comment="有效状态: 0->无效; 1->有效"
    )
    
    total_income: Mapped[Decimal] = mapped_column(
        DECIMAL(36, 18),
        nullable=True,
        default=Decimal("0"),
        comment="累计收益(单位: USDT)"
    )

    acceleration_quota: Mapped[Decimal] = mapped_column(
        DECIMAL(36, 18),
        nullable=False,
        default=Decimal("0"),
        server_default="0",
        comment="剩余加速额度（TAKER），多次赔付累计"
    )

    __table_args__ = ({"comment": "用户算力钱包表"},)

