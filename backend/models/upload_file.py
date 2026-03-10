from typing import Optional

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from models.base import BaseModel


class UploadFile(BaseModel):
    __tablename__ = "upload_file"

    name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        comment="文件名称",
    )

    url: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
        comment="访问地址",
    )

    note: Mapped[Optional[str]] = mapped_column(
        String(500),
        nullable=True,
        comment="备注",
    )

    __table_args__ = (
        {"comment": "上传文件表"},
    )

