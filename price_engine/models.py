"""
Price Engine Database Models

定义价格引擎需要访问的数据库模型。
"""
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, DECIMAL, DateTime, Index, String
from sqlalchemy.orm import Mapped, mapped_column, DeclarativeBase


class Base(DeclarativeBase):
    """SQLAlchemy 声明式基类"""
    pass


class PriceTargetModel(Base):
    """
    价格目标模型
    
    对应 backend 的 price_targets 表。
    """
    
    __tablename__ = "price_targets"
    
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    symbol: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    target_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    target_price: Mapped[Decimal] = mapped_column(DECIMAL(20, 8), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    
    __table_args__ = (
        Index("idx_symbol_target_time_active", "symbol", "target_time", "is_active"),
        CheckConstraint("target_price > 0", name="ck_target_price_positive"),
    )
