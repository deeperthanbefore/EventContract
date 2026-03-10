"""
管理员模型模块

定义后台管理系统的管理员数据模型
"""
import secrets
from typing import Optional

from sqlalchemy import Boolean, String
from sqlalchemy.orm import Mapped, mapped_column

from models.base import BaseModel


class Admin(BaseModel):
    """
    管理员模型
    
    表示后台管理系统的管理员，通过钱包地址进行身份验证
    
    字段:
        wallet_address: 钱包地址（唯一标识符，存储为小写）
        nonce: 用于签名验证的随机数
        is_active: 是否活跃（用于禁用管理员）
    """
    
    __tablename__ = "admins"
    
    # 钱包地址字段（唯一，存储为小写）
    wallet_address: Mapped[str] = mapped_column(
        String(42),
        unique=True,
        nullable=False,
        index=True,
        comment="钱包地址（唯一标识符，存储为小写）"
    )
    
    # 签名验证随机数
    nonce: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default=lambda: secrets.token_hex(32),
        comment="用于签名验证的随机数"
    )
    
    # 是否活跃
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        index=True,
        comment="是否活跃"
    )
    
    @classmethod
    def normalize_wallet_address(cls, wallet_address: str) -> str:
        """
        标准化钱包地址（转为小写）
        
        Args:
            wallet_address: 原始钱包地址
            
        Returns:
            str: 小写的钱包地址
        """
        return wallet_address.lower()
    
    def regenerate_nonce(self) -> str:
        """
        重新生成 nonce
        
        Returns:
            str: 新的 nonce 值
        """
        self.nonce = secrets.token_hex(32)
        return self.nonce
    
    def __repr__(self) -> str:
        """
        字符串表示
        
        Returns:
            str: 管理员的字符串表示
        """
        return (
            f"Admin(id={self.id!r}, "
            f"wallet_address={self.wallet_address!r}, "
            f"is_active={self.is_active!r})"
        )
