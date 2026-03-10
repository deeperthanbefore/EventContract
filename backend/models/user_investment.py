from decimal import Decimal
from typing import Optional

from sqlalchemy import Integer, String, DECIMAL
from sqlalchemy.orm import Mapped, mapped_column

from models.base import BaseModel


class UserInvestment(BaseModel):
    """
    用户投资模型
    """
    __tablename__ = "user_investment"

    user_id: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        index=True,
        comment="用户id"
    )

    amount: Mapped[Decimal] = mapped_column(
        DECIMAL(36, 18),
        default=0,
        comment="金额"
    )

    usdt_quantity: Mapped[Decimal] = mapped_column(
        DECIMAL(36, 18),
        default=0,
        comment="USDT数量"
    )

    token_quantity: Mapped[Decimal] = mapped_column(
        DECIMAL(36, 18),
        default=0,
        comment="token数量"
    )

    power_ratio: Mapped[Decimal] = mapped_column(
        DECIMAL(15, 2),
        default=0,
        comment="算力倍率"
    )

    power_value: Mapped[Decimal] = mapped_column(
        DECIMAL(36, 18),
        default=0,
        comment="算力值"
    )

    source_type: Mapped[int] = mapped_column(
        Integer,
        nullable=True,
        default=0,
        comment="来源类型: 0->合约入金; 1->保险赔付; 2->内部资产入金"
    )

    hash: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
        comment="hash"
    )

    status: Mapped[int] = mapped_column(
        Integer,
        nullable=True,
        default=0,
        comment="状态: 0->未查询; 1->成功; 2->失败"
    )

    __table_args__ = (
        {"comment": "用户投资表"},
    )
