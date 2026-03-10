"""
AI预测配置模型模块

定义AI预测相关的配置数据模型
"""
from sqlalchemy import Index, String, JSON
from sqlalchemy.orm import Mapped, mapped_column

from models.base import BaseModel


class AIPredictionConfig(BaseModel):
    """
    AI预测配置模型
    
    表示AI预测相关的各种配置，采用键值对形式存储，便于灵活扩展
    
    字段:
        config_key: 配置键（如"privilege_price", "daily_purchase_limit"）
        config_value: JSON类型，存储配置值
        created_at: 创建时间
        updated_at: 更新时间
    """
    
    __tablename__ = "ai_prediction_configs"
    
    # 配置键
    config_key: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        unique=True,
        index=True,
        comment="配置键"
    )
    
    # 配置值（JSON类型）
    config_value: Mapped[dict] = mapped_column(
        JSON,
        nullable=False,
        comment="配置值（JSON格式）"
    )
    
    # 表级索引
    __table_args__ = (
        Index("idx_config_key", "config_key"),
    )
    
    def __repr__(self) -> str:
        """
        字符串表示
        
        Returns:
            str: AI预测配置的字符串表示
        """
        return (
            f"AIPredictionConfig(id={self.id!r}, "
            f"config_key={self.config_key!r}, "
            f"config_value={self.config_value!r})"
        )
