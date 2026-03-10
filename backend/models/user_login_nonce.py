"""
用户登录 Nonce 模型

用于存储钱包登录挑战，防止签名重放攻击。
"""

from datetime import datetime

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from models.base import BaseModel


class UserLoginNonce(BaseModel):
    """用户登录挑战模型"""

    __tablename__ = "user_login_nonces"

    wallet_address: Mapped[str] = mapped_column(
        String(42),
        nullable=False,
        unique=True,
        index=True,
        comment="钱包地址（小写）",
    )
    nonce: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        unique=True,
        index=True,
        comment="登录挑战 nonce",
    )
    message: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
        comment="用于签名的完整消息",
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
        comment="挑战过期时间",
    )
    used_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        index=True,
        comment="挑战消费时间（为空表示未消费）",
    )

