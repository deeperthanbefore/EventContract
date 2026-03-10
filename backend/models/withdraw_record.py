from typing import Optional
from decimal import Decimal
from datetime import datetime

from sqlalchemy import Integer, String, DECIMAL, DateTime
from sqlalchemy.orm import Mapped, mapped_column

from models.base import BaseModel


class WithdrawRecord(BaseModel):
    __tablename__ = "withdraw_record"

    user_id: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        index=True,
        comment="用户id"
    )

    address: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        comment="地址"
    )
    
    token_symbol: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        comment="代币符号(USDT)"
    )

    value: Mapped[Decimal] = mapped_column(
        DECIMAL(18, 6),
        nullable=False,
        default=Decimal("0"),
        comment="提现金额"
    )

    poundage: Mapped[Decimal] = mapped_column(
        DECIMAL(18, 6),
        nullable=False,
        default=Decimal("0"),
        comment="手续费"
    )
    
    actual_value: Mapped[Decimal] = mapped_column(
        DECIMAL(18, 6),
        nullable=False,
        default=Decimal("0"),
        comment="扣出手续费后的值"
    )
    
    hash: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
        comment="hash"
    )

    audit_status: Mapped[int] = mapped_column(
        Integer,
        nullable=True,
        comment="审核状态: 0->申请中; 1->通过; 2->未通过"
    )

    hash_status: Mapped[int] = mapped_column(
        Integer,
        nullable=True,
        comment="状态: 0->未查询; 1->成功; 2->失败"
    )

    failed_reason: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
        comment="失败原因"
    )
    
    arrived_time: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="到账时间"
    )

    __table_args__ = (
        {"comment": "提现记录表"},
    )


