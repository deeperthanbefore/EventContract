from decimal import Decimal

from sqlalchemy import Integer, DECIMAL, Numeric
from sqlalchemy.orm import Mapped, mapped_column

from models.base import BaseModel


class MemberFinancing(BaseModel):

    __tablename__ = "member_financing"

    user_id: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        index=True,
        comment="用户ID"
    )

    product_id: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        comment="理财产品ID"
    )

    amount: Mapped[Decimal] = mapped_column(
        DECIMAL(18, 6),
        nullable=False,
        default=Decimal("0"),
        comment="金额"
    )

    period: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        comment="周期(天)"
    )

    income_ratio: Mapped[Decimal] = mapped_column(
        Numeric(10, 4),
        nullable=False,
        default=Decimal("0"),
        comment="日化收益率"
    )

    output_day: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        comment="已产出天数"
    )

    output_amount: Mapped[Decimal] = mapped_column(
        DECIMAL(18, 6),
        nullable=False,
        default=Decimal("0"),
        comment="已产出金额"
    )

    status: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        comment="状态: 0->已结束; 1->产出中"
    )

    __table_args__ = (
        {"comment": "会员理财表"},
    )


