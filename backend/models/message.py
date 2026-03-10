from typing import Optional

from sqlalchemy import Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from models.base import BaseModel


class Message(BaseModel):
    __tablename__ = "message"

    message_category_id: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        index=True,
        comment="消息分类id",
    )

    message_category_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        comment="消息分类名称",
    )

    title: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        comment="标题",
    )

    cover_url: Mapped[Optional[str]] = mapped_column(
        String(500),
        nullable=True,
        comment="封面URL",
    )

    content: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        comment="内容",
    )

    language: Mapped[str] = mapped_column(
        String(10),
        nullable=False,
        comment="语言",
    )

    delete_status: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        comment="删除状态: 0->未删除; 1->已删除"
    )

    __table_args__ = ({"comment": "消息表"},)

