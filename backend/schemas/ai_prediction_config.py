from typing import List, Optional, Any
from pydantic import BaseModel, Field


class AIPredictionConfigItem(BaseModel):
    id: int
    config_key: str
    config_value: Any
    updated_at: str


class AIPredictionConfigListResponse(BaseModel):
    items: List[AIPredictionConfigItem]
    total: int
    page: int
    limit: int


class UpdateAIPredictionConfigRequest(BaseModel):
    config_value: Any = Field(...)
