from decimal import Decimal

from sqlalchemy import Integer, String, DECIMAL, Numeric
from sqlalchemy.orm import Mapped, mapped_column

from models.base import BaseModel


class FinancingProduct(BaseModel):
    __tablename__ = "financing_product"

    name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        comment="名称"
    )

    period: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        comment="周期(天)"
    )
    
    min_amount: Mapped[Decimal] = mapped_column(
        DECIMAL(10, 2),
        nullable=False,
        default=Decimal("0"),
        comment="最小金额"
    )

    max_amount: Mapped[Decimal] = mapped_column(
        DECIMAL(10, 2),
        nullable=False,
        default=Decimal("0"),
        comment="最大金额"
    )

    income_ratio: Mapped[Decimal] = mapped_column(
        Numeric(10, 4),
        nullable=False,
        default=Decimal("0"),
        comment="日化收益率"
    )

    delete_status: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        comment="删除状态: 0->未删除; 1->已删除"
    )

    __table_args__ = (
        {"comment": "理财产品表"},
    )


