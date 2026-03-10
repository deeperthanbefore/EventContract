from typing import Optional

from sqlalchemy import String, Integer
from sqlalchemy.orm import Mapped, mapped_column

from models.base import BaseModel


class CoinInfo(BaseModel):
    __tablename__ = "coin_info"

    name: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        comment="币种名称",
    )

    symbol: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        comment="币种符号",
    )

    icon_url: Mapped[Optional[str]] = mapped_column(
        String(500),
        nullable=True,
        comment="币种图标URL",
    )

    price: Mapped[Optional[str]] = mapped_column(
        String(64),
        nullable=True,
        comment="币种当前价格",
    )

    change_percent: Mapped[Optional[str]] = mapped_column(
        String(64),
        nullable=True,
        comment="币种价格变化百分比",
    )

    high_price: Mapped[Optional[str]] = mapped_column(
        String(64),
        nullable=True,
        comment="币种24小时最高价",
    )

    low_price: Mapped[Optional[str]] = mapped_column(
        String(64),
        nullable=True,
        comment="币种24小时最低价",
    )

    volume: Mapped[Optional[str]] = mapped_column(
        String(64),
        nullable=True,
        comment="币种24小时成交量",
    )

    quote_volume: Mapped[Optional[str]] = mapped_column(
        String(64),
        nullable=True,
        comment="币种24小时成交额",
    )

    sort: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
        comment="排序",
    )

    type: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
        comment="类型: 0->加密货币; 1->外汇; 2->大宗商品",
    )

    hot_status: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
        comment="热门状态: 0->否; 1->是",
    )

    new_status: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
        comment="新币状态: 0->否; 1->是",
    )

    delete_status: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
        comment="删除状态: 0->未删除; 1->已删除",
    )

    decimal_precision: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
        comment="价格精度，-1表示小数点后1位，-2表示小数点后2位，以此类推",
    )

    __table_args__ = ({"comment": "币种信息表"},)

