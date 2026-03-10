from typing import Optional

from sqlalchemy import Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from models.base import BaseModel


class DataDictionary(BaseModel):
    __tablename__ = "data_dictionary"

    name: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        comment="名称"
    )

    value: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        comment="值",
    )

    comment: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        comment="备注"
    )

    show_status: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        comment="是否展示（1：展示；0：不展示）"
    )

    __table_args__ = ({"comment": "数据字典表"},
    )


