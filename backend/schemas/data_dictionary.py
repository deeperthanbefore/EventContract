"""
数据字典相关的 Pydantic Schema 定义
"""

from pydantic import BaseModel, ConfigDict, Field
from typing import List


class DataDictionaryItem(BaseModel):
    """数据字典项"""
    name: str = Field(..., description="名称")
    value: str = Field(..., description="值")
    comment: str | None = Field(None, description="备注")


class DataDictionaryListResponse(BaseModel):
    """数据字典列表响应"""
    items: List[DataDictionaryItem] = Field(default_factory=list, description="数据字典项列表")
    total: int = Field(..., description="总条数")
    page: int = Field(..., description="页码")
    limit: int = Field(..., description="每页数量")

    @classmethod
    def from_models(cls, items: list["DataDictionary"], total: int, page: int, limit: int) -> "DataDictionaryListResponse":
        return cls(
            items=[
                DataDictionaryItem(name=item.name, value=item.value, comment=item.comment)
                for item in items
            ],
            total=total,
            page=page,
            limit=limit,
        )


class UpdateDataDictionaryRequest(BaseModel):
    """更新数据字典请求（仅允许修改 value）"""
    value: str = Field(..., description="新的值")
    rich_text: bool | None = Field(None, description="是否为富文本内容，仅前端用来选择编辑器")

