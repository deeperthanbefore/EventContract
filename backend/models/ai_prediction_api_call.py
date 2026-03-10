"""
AI预测API调用记录模型模块

定义AI预测API调用记录的数据模型，用于存储用户调用AI预测接口的详细信息
"""
from decimal import Decimal
from datetime import datetime
from typing import Optional

from sqlalchemy import ForeignKey, Integer, String, Boolean, JSON, DECIMAL, Index, DateTime
from sqlalchemy.orm import Mapped, mapped_column, relationship

from models.base import BaseModel
from models.user import User


class AIPredictionAPICall(BaseModel):
    """
    AI预测API调用记录模型
    
    表示用户调用AI预测接口的记录，包含调用参数、API响应、预测结果等信息
    
    字段:
        user_id: 用户ID（外键）
        symbol: 市场符号（如BTC/TAKER）
        kline_data: JSON类型，存储K线数据
        api_response: JSON类型，存储外部API响应
        prediction_result: 预测结果（bullish或bearish）
        bullish_probability: 看涨概率
        bearish_probability: 看跌概率
        success: 是否成功（布尔值）
        error_message: 错误信息（如果失败）
        created_at: 创建时间
        updated_at: 更新时间
    
    关系:
        user: 所属用户
    """
    
    __tablename__ = "ai_prediction_api_calls"
    
    # 用户关联
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
        comment="用户ID，0表示系统用户"
    )
    
    # 市场符号
    symbol: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
        comment="市场符号（如BTC/TAKER）"
    )
    
    # K线数据（JSON类型）
    kline_data: Mapped[dict] = mapped_column(
        JSON,
        nullable=False,
        comment="K线数据（JSON格式）"
    )
    
    # 外部API响应（JSON类型）
    api_response: Mapped[Optional[dict]] = mapped_column(
        JSON,
        nullable=True,
        comment="外部API响应（JSON格式）"
    )
    
    # 预测结果
    prediction_result: Mapped[Optional[str]] = mapped_column(
        String(10),
        nullable=True,
        comment="预测结果（bullish或bearish）"
    )
    
    # 看涨概率
    bullish_probability: Mapped[Optional[Decimal]] = mapped_column(
        DECIMAL(10, 8),
        nullable=True,
        comment="看涨概率"
    )
    
    # 看跌概率
    bearish_probability: Mapped[Optional[Decimal]] = mapped_column(
        DECIMAL(10, 8),
        nullable=True,
        comment="看跌概率"
    )
    
    # 是否成功
    success: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        comment="是否成功"
    )
    
    # 错误信息
    error_message: Mapped[Optional[str]] = mapped_column(
        String(500),
        nullable=True,
        comment="错误信息（如果失败）"
    )
    
    # 预测K线时间
    prediction_kline_time: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="预测对应的K线时间"
    )
    
    # 关系定义
    user: Mapped["User"] = relationship(
        "User",
        backref="ai_prediction_api_calls"
    )
    
    # 表级索引
    __table_args__ = (
        Index("idx_symbol", "symbol"),
        Index("idx_success", "success"),
        Index("idx_created_at", "created_at"),
    )
    
    def __repr__(self) -> str:
        """
        字符串表示
        
        Returns:
            str: AI预测API调用记录的字符串表示
        """
        return (
            f"AIPredictionAPICall(id={self.id!r}, "
            f"user_id={self.user_id!r}, "
            f"symbol={self.symbol!r}, "
            f"success={self.success!r}, "
            f"prediction_result={self.prediction_result!r}, "
            f"bullish_probability={self.bullish_probability!r}, "
            f"bearish_probability={self.bearish_probability!r})"
        )
