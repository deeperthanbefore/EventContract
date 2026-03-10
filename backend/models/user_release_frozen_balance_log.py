"""
用户释放冻结余额日志模型模块
"""
from typing import Optional
from decimal import Decimal
from sqlalchemy import Integer, String, BIGINT, DECIMAL
from sqlalchemy.orm import Mapped, mapped_column

from models.base import BaseModel


class UserReleaseFrozenBalanceLog(BaseModel):
    """
    用户释放冻结余额日志模型
    """
    __tablename__ = "user_release_frozen_balance_log"
    
    user_id: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        index=True,
        comment="用户id"
    )

    chain_id: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        comment="链 ID"
    )
    
    token_symbol: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        default="",
        comment="代币符号"
    )
    
    trade_type: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        comment="交易类型: 0->收入; 1->支出"
    )
    
    trade_item: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        comment="交易项目"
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
    
    note: Mapped[Optional[str]] = mapped_column(
        String(255),
        default=None,
        comment="备注"
    )
    
    source_id: Mapped[Optional[int]] = mapped_column(
        BIGINT,
        default=None,
        comment="来源表id(可为空)"
    )

    __table_args__ = (
        {"comment": "用户释放冻结余额日志表"},
    )