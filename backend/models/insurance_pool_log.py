"""
保险池日志模型模块
"""
from typing import Optional
from decimal import Decimal
from sqlalchemy import Integer, String, BIGINT, DECIMAL
from sqlalchemy.orm import Mapped, mapped_column

from models.base import BaseModel


class InsurancePoolLog(BaseModel):
    """
    保险池日志模型
    """
    __tablename__ = "insurance_pool_log"
    
    trade_type: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        comment="交易类型: 0->收入; 1->支出"
    )
    
    value: Mapped[Decimal] = mapped_column(
        DECIMAL(36, 18),
        nullable=False,
        default=Decimal("0"),
        comment="交易金额"
    )
    
    before_balance: Mapped[Decimal] = mapped_column(
        DECIMAL(36, 18),
        nullable=False,
        default=Decimal("0"),
        comment="交易前余额"
    )
    
    after_balance: Mapped[Decimal] = mapped_column(
        DECIMAL(36, 18),
        nullable=False,
        default=Decimal("0"),
        comment="交易后余额"
    )
    
    title: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        default="",
        comment="交易标题"
    )
    
    source_id: Mapped[Optional[int]] = mapped_column(
        BIGINT,
        default=None,
        comment="来源表id(可为空)"
    )
    
    __table_args__ = (
        {"comment": "保险池日志表"},
    )