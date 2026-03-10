"""
用户模型模块

定义通过钱包地址登录的用户数据模型
"""
from typing import List, Optional

from sqlalchemy import CheckConstraint, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from models.base import BaseModel


class User(BaseModel):
    """
    用户模型
    
    表示通过钱包地址登录的用户，支持用户级别系统和邀请关系追踪
    
    字段:
        wallet_address: 钱包地址（唯一标识符）
        user_level: 用户级别（0 表示新用户不参与分成，1-9 表示参与分成的级别）
        user_level_type: 用户级别类型（0->自动; 1->手动）
        referrer_id: 邀请人 ID（外键，可为空）
        referrer_code: 邀请码（唯一标识符）
    
    关系:
        referrer: 邀请当前用户的上级用户
        referrals: 当前用户邀请的所有下级用户
    """
    
    __tablename__ = "users"
    
    # 钱包地址字段
    wallet_address: Mapped[str] = mapped_column(
        String(42),
        unique=True,
        nullable=False,
        index=True,
        comment="钱包地址（唯一标识符）"
    )
    
    # 用户级别字段
    user_level: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        index=True,
        comment="用户级别"
    )

    # 用户级别类型（0->自动; 1->手动）
    user_level_type: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        comment="用户级别类型（0->自动; 1->手动）"
    )
    
    # 邀请人 ID 外键字段
    referrer_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="邀请人 ID"
    )
    
    # 邀请码字段
    referrer_code: Mapped[Optional[str]] = mapped_column(
        String(10),
        nullable=True,
        index=True,
        comment="邀请码（唯一标识符）"
    )
    
    # 关系定义
    # 多对一关系：指向邀请人
    referrer: Mapped[Optional["User"]] = relationship(
        "User",
        remote_side="User.id",
        back_populates="referrals",
        foreign_keys=[referrer_id]
    )
    
    # 一对多关系：指向所有被邀请用户
    referrals: Mapped[List["User"]] = relationship(
        "User",
        back_populates="referrer",
        foreign_keys=[referrer_id],
        cascade="all"
    )
    
    # 一对多关系：指向用户的所有余额记录
    balances: Mapped[List["UserBalance"]] = relationship(
        "UserBalance",
        back_populates="user",
        cascade="all, delete-orphan"
    )
    
    # 表级约束
    __table_args__ = (
        CheckConstraint("user_level >= -1", name="ck_users_user_level_valid"),
    )
    
    def __repr__(self) -> str:
        """
        字符串表示
        
        Returns:
            str: 用户的字符串表示
        """
        return (
            f"User(id={self.id!r}, "
            f"wallet_address={self.wallet_address!r}, "
            f"user_level={self.user_level!r}, "
            f"user_level_type={self.user_level_type!r}, "
            f"referrer_id={self.referrer_id!r}, "
            f"referrer_code={self.referrer_code!r})"
        )
