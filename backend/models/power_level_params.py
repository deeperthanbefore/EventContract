from decimal import Decimal

from sqlalchemy import Integer, String, DECIMAL
from sqlalchemy.orm import Mapped, mapped_column

from models.base import BaseModel


class PowerLevelParams(BaseModel):
    __tablename__ = "power_level_params"

    level: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        comment="等级",
    )

    requisite_one: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        comment="升级条件1",
    )

    requisite_two: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        comment="升级条件2",
    )

    requisite_three: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        comment="升级条件3",
    )

    reward_ratio: Mapped[Decimal] = mapped_column(
        DECIMAL(15, 2),
        nullable=False,
        comment="奖励比例(系数)",
    )

    __table_args__ = (
        {"comment": "算力等级参数表"},
    )

