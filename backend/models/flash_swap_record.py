from typing import Optional
from decimal import Decimal

from sqlalchemy import Integer, String, DECIMAL
from sqlalchemy.orm import Mapped, mapped_column

from models.base import BaseModel


class FlashSwapRecord(BaseModel):
    __tablename__ = "flash_swap_record"

    user_id: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        index=True,
        comment="用户id"
    )

    swap_type: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
        comment="兑换类型(0: USDT兑换为平台币, 1: 平台币兑换为USDT)"
    )

    before_value: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        comment="兑换前金额"
    )

    after_value: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        comment="兑换后金额"
    )

    poundage: Mapped[Decimal] = mapped_column(
        DECIMAL(18, 6),
        nullable=False,
        default=Decimal("0"),
        comment="手续费"
    )

    __table_args__ = (
        {"comment": "兑换记录表"},
    )


