"""
价格快照模型模块

定义价格查询历史记录数据模型，用于审计和追溯
"""
from decimal import Decimal
from typing import Optional

from sqlalchemy import (
    CheckConstraint,
    DECIMAL,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from models.base import BaseModel


class PriceSnapshot(BaseModel):
    """
    价格快照模型

    记录每次价格查询的快照数据，用于审计和追溯

    字段:
        symbol: 交易对符号（平台格式如 BTC/TAKER，或币安格式如 BTCUSDT）
        price: 价格（混合价格或真实价格）
        real_price: 真实价格（仅混合价格记录需要，可为空）
        source: 价格来源
            - SOURCE_TICKER: 实时价格
            - SOURCE_KLINE: K线收盘价
            - SOURCE_KLINE_CACHE: 结算价格缓存（K线缓存命中）
            - PRICE_ENGINE_MIXED: 价格引擎混合价格
            - REDIS_CACHE: Redis缓存价格
            - PRICE_ENGINE_BACKFILL: 分钟开头回填（混合价格阶段开始时）
            - PRICE_ENGINE_TAIL_FILL: 分钟结尾补足（混合价格阶段结束时）
        timestamp: 快照时间戳
        position_id: 关联的持仓 ID（可选，用于关联开仓/平仓价格）

    关系:
        position: 关联的持仓记录
    """
    
    __tablename__ = "price_snapshots"
    
    # 交易对符号
    symbol: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        index=True,
        comment="交易对符号（如 BTC/TAKER、BTCUSDT、XAUUSD）"
    )
    
    # 价格（混合价格或真实价格）
    price: Mapped[Decimal] = mapped_column(
        DECIMAL(20, 8),
        nullable=False,
        comment="价格（混合价格或真实价格）"
    )
    
    # 真实价格（仅混合价格记录需要，可为空）
    real_price: Mapped[Optional[Decimal]] = mapped_column(
        DECIMAL(20, 8),
        nullable=True,
        comment="真实价格（仅 PRICE_ENGINE_MIXED 来源需要，用于区分混合价格和真实价格）"
    )
    
    # 价格来源
    source: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        comment="价格来源（SOURCE_TICKER, SOURCE_KLINE, SOURCE_KLINE_CACHE, PRICE_ENGINE_MIXED, REDIS_CACHE, PRICE_ENGINE_BACKFILL, PRICE_ENGINE_TAIL_FILL）"
    )
    
    # 快照时间戳（覆盖基类的 created_at，使用 timestamp 字段名）
    timestamp: Mapped[func.now()] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        comment="快照时间戳"
    )
    
    # 关联的持仓 ID（可选）
    position_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("positions.id", ondelete="SET NULL"),
        nullable=True,
        comment="关联的持仓 ID"
    )
    
    # 关系
    position: Mapped[Optional["Position"]] = relationship("Position")
    
    # 表级约束和索引
    __table_args__ = (
        # 复合索引：用于按交易对和时间查询价格历史
        Index("idx_symbol_timestamp", "symbol", "timestamp"),
        # 检查约束：价格必须大于 0
        CheckConstraint("price > 0", name="ck_price_positive"),
        # 检查约束：真实价格必须大于 0（如果不为空）
        CheckConstraint("real_price IS NULL OR real_price > 0", name="ck_real_price_positive"),
        # 检查约束：价格来源必须是有效值
        # 需求 2.6: 支持 REDIS_CACHE 来源（从价格引擎的 Redis 缓存获取）
        # K线混合策略: 支持 PRICE_ENGINE_BACKFILL（分钟开头回填）和 PRICE_ENGINE_TAIL_FILL（分钟结尾补足）
        # 结算缓存优化: 支持 SOURCE_KLINE_CACHE（从结算价格缓存获取）
        CheckConstraint(
            "source IN ('SOURCE_TICKER', 'SOURCE_KLINE', 'SOURCE_KLINE_CACHE', 'PRICE_ENGINE_MIXED', 'REDIS_CACHE', 'PRICE_ENGINE_BACKFILL', 'PRICE_ENGINE_TAIL_FILL')",
            name="ck_source_valid"
        ),
    )
    
    def __repr__(self) -> str:
        """
        字符串表示
        
        Returns:
            str: 价格快照的字符串表示
        """
        return (
            f"PriceSnapshot(id={self.id!r}, "
            f"symbol={self.symbol!r}, "
            f"price={self.price!r}, "
            f"real_price={self.real_price!r}, "
            f"source={self.source!r}, "
            f"position_id={self.position_id!r})"
        )
