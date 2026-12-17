from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class AccountBanRequest(BaseModel):
    reason: str = Field(
        ...,
        min_length=5,
        max_length=500,
    )


class AccountSecurityActionResponse(BaseModel):
    id: UUID
    target_user_id: UUID | None
    target_email: str
    target_role: str
    performed_by_super_admin_id: UUID | None
    action_type: str
    reason: str | None
    created_at: datetime

    class Config:
        from_attributes = True