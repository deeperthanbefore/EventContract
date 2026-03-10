"""
分销处理队列模型模块

定义分销处理队列的模型，用于处理分销相关的异步任务
"""

from sqlalchemy import Integer, Index
from sqlalchemy.orm import Mapped, mapped_column

from models.base import BaseModel


class DistributionHandleQueue(BaseModel):
    """
    分销处理队列模型
    
    表示分销系统中的处理队列，用于异步处理注册、下单等分销相关任务
    
    字段:
        source_id: 来源ID（关联到注册或订单记录）
        type: 处理类型 (0->注册; 1->下单)
        handle_status: 处理状态 (0->未处理; 1->已处理)
    """
    
    __tablename__ = "distribution_handle_queue"
    
    # 来源ID
    source_id: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        index=True,
        comment="来源表ID"
    )
    
    # 处理类型
    type: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        comment="处理类型: 0->注册; 1->下单"
    )
    
    # 处理状态
    handle_status: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        comment="处理状态: 0->未处理; 1->已处理"
    )
    
    __table_args__ = (
        Index("idx_dhq_handle_status", "handle_status"),
        {"comment": "分销处理队列表"},
    )