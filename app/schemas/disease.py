from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class DiseaseCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    waiting_period_months: int = Field(..., ge=0)


class DiseaseWaitingPeriodUpdate(BaseModel):
    waiting_period_months: int = Field(..., ge=0)

class DiseaseResponse(BaseModel):
    id: UUID
    name: str
    waiting_period_months: int
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)