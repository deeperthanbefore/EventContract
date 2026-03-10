"""
用户保险钱包模型模块
"""
from decimal import Decimal

from sqlalchemy import Integer, DECIMAL
from sqlalchemy.orm import Mapped, mapped_column

from models.base import BaseModel


class UserInsuranceWallet(BaseModel):
    __tablename__ = "user_insurance_wallet"

    user_id: Mapped[int] = mapped_column(Integer,
        nullable=True,
        index=True,
        comment="用户 ID"
    )
        
    balance: Mapped[Decimal] = mapped_column(
        DECIMAL(36, 18),
        nullable=True,
        default=Decimal("0"),
        comment="余额"
    )

    locked_balance: Mapped[Decimal] = mapped_column(
        DECIMAL(36, 18),
        nullable=True,
        default=Decimal("0"),
        comment="锁定余额"
    )

    switch: Mapped[int] = mapped_column(
        Integer,
        nullable=True,
        default=0,
        comment="AI预测保险开关: 0->关闭; 1->开启"
    )

    event_switch: Mapped[int] = mapped_column(
        Integer,
        nullable=True,
        default=0,
        comment="事件合约保险开关: 0->关闭; 1->开启"
    )

    __table_args__ = ({"comment": "用户保险钱包表"},)

