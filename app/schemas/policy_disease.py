from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class PolicyDiseaseCreate(BaseModel):
    disease_id: UUID
    premium_increase_percentage: Decimal = Field(default=Decimal("2.00"), ge=0, le=100)


class PolicyDiseaseResponse(BaseModel):
    id: UUID
    policy_id: UUID
    disease_id: UUID
    disease_name: str
    premium_increase_percentage: Decimal
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
