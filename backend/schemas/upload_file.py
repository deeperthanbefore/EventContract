from typing import List, Optional
from pydantic import BaseModel


class UploadFileItem(BaseModel):
    id: int
    name: Optional[str]
    url: Optional[str]
    note: Optional[str]
    created_at: str


class UploadFileListResponse(BaseModel):
    items: List[UploadFileItem]
    total: int
    page: int
    limit: int

