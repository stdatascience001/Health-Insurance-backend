from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class DiseaseCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)


class DiseaseResponse(BaseModel):
    id: UUID
    name: str
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)