from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from models.base import BaseModel


class MessageCategory(BaseModel):
    __tablename__ = "message_category"

    name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        comment="分类名称"
    )

    language: Mapped[str] = mapped_column(
        String(10),
        nullable=False,
        comment="语言"
    )

    __table_args__ = ({"comment": "消息分类表"},)

