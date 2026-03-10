from datetime import datetime
from typing import Optional

from sqlalchemy import BigInteger, DateTime, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from database import Base


class ExternalUser(Base):
    """外部用户表，存储外部系统导入的用户 UID 及上下级关系"""

    __tablename__ = "external_users"

    # 外部系统雪花 ID，作为主键
    uid: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=False,
        comment="外部系统用户 ID（雪花 ID）"
    )

    # 上级用户的外部 UID
    parent_uid: Mapped[Optional[int]] = mapped_column(
        BigInteger,
        nullable=True,
        comment="上级用户的外部 UID"
    )

    # 钱包地址（可能为空，后续填入）
    wallet_address: Mapped[Optional[str]] = mapped_column(
        String(42),
        unique=True,
        nullable=True,
        comment="钱包地址"
    )

    # 用户等级
    user_level: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        comment="用户等级"
    )

    # 用户等级类型（0->自动; 1->手动）
    user_level_type: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        comment="用户等级类型（0->自动; 1->手动）"
    )

    uno: Mapped[Optional[str]] = mapped_column(
        String(64),
        nullable=True,
        comment="用户在 UniLive 平台的id"
    )

    # 邀请码
    referrer_code: Mapped[Optional[str]] = mapped_column(
        String(10),
        nullable=True,
        comment="邀请码"
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        comment="创建时间"
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
        comment="更新时间"
    )

    __table_args__ = (
        Index("ix_external_users_parent_uid", "parent_uid"),
        {"comment": "外部用户表"},
    )
