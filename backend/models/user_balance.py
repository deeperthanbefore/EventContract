"""
用户余额模型模块

定义用户资产余额数据模型，支持平台币和多链资产
"""
from decimal import Decimal
from typing import Optional

from sqlalchemy import (
    CheckConstraint,
    DECIMAL,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from models.base import BaseModel


class UserBalance(BaseModel):
    """
    用户余额模型
    
    存储用户在不同区块链上的代币余额，包括平台币 TAKER 和链上资产
    
    字段:
        user_id: 用户 ID（外键）
        chain_id: 链 ID（0=平台内部, 1=Ethereum, 56=BSC, 137=Polygon, 42161=Arbitrum, 10=Optimism）
        token_symbol: 代币符号（如 TAKER, USDT, ETH）
        token_address: 代币合约地址（平台币为 NULL, native token 为 0x0）
        balance: 总余额
        frozen_balance: 冻结余额（因提现、交易等操作暂时锁定）
    
    关系:
        user: 所属用户
    
    约束:
        - 唯一约束：(user_id, chain_id, token_symbol, token_address)
        - 检查约束：balance >= 0
        - 检查约束：frozen_balance >= 0
        - 检查约束：frozen_balance <= balance
    """
    
    __tablename__ = "user_balances"
    
    # 用户关联
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="用户 ID"
    )
    
    # 链信息
    chain_id: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        index=True,
        comment="链 ID (0=平台内部, 1=Ethereum, 56=BSC, 137=Polygon, 42161=Arbitrum, 10=Optimism)"
    )
    
    # 代币信息
    token_symbol: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        index=True,
        comment="代币符号 (如 TAKER, USDT, ETH)"
    )
    
    token_address: Mapped[Optional[str]] = mapped_column(
        String(42),
        nullable=True,
        comment="代币合约地址 (平台币为 NULL, native token 为 0x0)"
    )
    
    # 余额信息
    balance: Mapped[Decimal] = mapped_column(
        DECIMAL(36, 18),
        nullable=False,
        default=Decimal("0"),
        comment="总余额"
    )
    
    frozen_balance: Mapped[Decimal] = mapped_column(
        DECIMAL(36, 18),
        nullable=False,
        default=Decimal("0"),
        comment="冻结余额"
    )

    release_frozen_balance: Mapped[Decimal] = mapped_column(
        DECIMAL(36, 18),
        nullable=False,
        default=Decimal("0"),
        comment="可释放冻结余额（流水解冻基数，由保险赔付等外部来源写入）"
    )
    
    # 关系
    user: Mapped["User"] = relationship("User", back_populates="balances")
    
    # 表级约束和索引
    __table_args__ = (
        # 唯一约束：每个用户在每条链上的每种代币只能有一条记录
        UniqueConstraint(
            "user_id", "chain_id", "token_symbol", "token_address",
            name="uq_user_chain_token"
        ),
        # 复合索引：用于按用户和链查询
        Index("ix_user_balances_user_chain", "user_id", "chain_id"),
        # 检查约束：余额必须非负
        CheckConstraint("balance >= 0", name="ck_balance_non_negative"),
        # 检查约束：冻结余额必须非负
        CheckConstraint("frozen_balance >= 0", name="ck_frozen_balance_non_negative"),
        # 检查约束：冻结余额不能超过总余额
        CheckConstraint("frozen_balance <= balance", name="ck_frozen_not_exceed_balance"),
    )
    
    def __repr__(self) -> str:
        """
        字符串表示
        
        Returns:
            str: 余额记录的字符串表示
        """
        return (
            f"UserBalance(id={self.id!r}, "
            f"user_id={self.user_id!r}, "
            f"chain_id={self.chain_id!r}, "
            f"token_symbol={self.token_symbol!r}, "
            f"balance={self.balance!r}, "
            f"frozen_balance={self.frozen_balance!r})"
        )
