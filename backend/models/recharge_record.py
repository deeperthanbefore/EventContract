from typing import Optional
from decimal import Decimal

from sqlalchemy import Integer, String, DECIMAL
from sqlalchemy.orm import Mapped, mapped_column

from models.base import BaseModel


class RechargeRecord(BaseModel):
    __tablename__ = "recharge_record"

    user_id: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        index=True,
        comment="用户id"
    )

    from_address: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
        comment="来源地址"
    )

    to_address: Mapped[str] = mapped_column(
        String(255),
        nullable=True,
        comment="目标地址"
    )

    token_symbol: Mapped[str] = mapped_column(
        String(64),
        nullable=True,
        comment="token符号"
    )

    value: Mapped[Decimal] = mapped_column(
        DECIMAL(18, 6),
        nullable=False,
        default=Decimal("0"),
        comment="充值金额"
    )

    hash: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
        comment="交易hash"
    )

    status: Mapped[int] = mapped_column(
        Integer,
        nullable=True,
        default=0,
        comment="状态: 0->未查询; 1->成功; 2->失败"
    )

    __table_args__ = (
        {"comment": "充值记录表"},
    )


