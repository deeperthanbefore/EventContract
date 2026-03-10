from pydantic import BaseModel, Field
from typing import List, Optional


class AdminMessageItem(BaseModel):
    id: int = Field(...)
    message_category_id: int = Field(...)
    message_category_name: str = Field(...)
    title: str = Field(...)
    content: str = Field(...)
    language: str = Field(...)
    updated_at: str = Field(..., description="更新时间 ISO 字符串")


class AdminMessageListResponse(BaseModel):
    items: List[AdminMessageItem] = Field(default_factory=list)
    total: int = Field(...)
    page: int = Field(...)
    limit: int = Field(...)


class CreateMessageRequest(BaseModel):
    title: str = Field(...)
    content: str = Field(..., description="富文本内容或纯文本")
    message_category_id: int = Field(...)
    language: Optional[str] = Field(default=None, description="语言，可选")


class UpdateMessageRequest(BaseModel):
    title: Optional[str] = Field(default=None)
    content: Optional[str] = Field(default=None, description="富文本内容或纯文本")
    message_category_id: Optional[int] = Field(default=None)
    language: Optional[str] = Field(default=None, description="语言，可选")


class MessageCategoryItem(BaseModel):
    id: int = Field(...)
    name: str = Field(...)
    language: str = Field(...)

