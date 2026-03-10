from decimal import Decimal
from typing import Optional

from sqlalchemy import Integer, DECIMAL
from sqlalchemy.orm import Mapped, mapped_column

from models.base import BaseModel


class PowerReleaseParams(BaseModel):
    """
    算力释放参数模型
    """
    __tablename__ = "power_release_params"

    start_amount: Mapped[Decimal] = mapped_column(
        DECIMAL(15, 2),
        nullable=False,
        comment="开始金额",
    )

    end_amount: Mapped[Decimal] = mapped_column(
        DECIMAL(15, 2),
        nullable=False,
        comment="结束金额",
    )

    ratio: Mapped[Decimal] = mapped_column(
        DECIMAL(15, 2),
        nullable=False,
        comment="释放比例",
    )

    delete_status: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
        default=0,
        comment="删除状态: 0->未删除; 1->已删除",
    )

    __table_args__ = (
        {"comment": "算力释放参数表"},
    )

