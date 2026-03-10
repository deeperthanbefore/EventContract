from decimal import Decimal

from sqlalchemy import DECIMAL
from sqlalchemy.orm import Mapped, mapped_column

from models.base import BaseModel


class InsurancePool(BaseModel):
    __tablename__ = "insurance_pool"

    amount: Mapped[Decimal] = mapped_column(
        DECIMAL(18, 6),
        nullable=True,
        default=Decimal("0"),
        comment="金额"
    )

    __table_args__ = (
        {"comment": "保险池"},
    )

