from datetime import datetime
from uuid import UUID
from pydantic import BaseModel


class LoginActivityResponse(BaseModel):
    id: UUID
    user_id: UUID | None
    super_admin_id: UUID | None
    email: str
    auth_method: str
    status: str
    failure_reason: str | None
    ip_address: str | None
    user_agent: str | None

    browser: str
    browser_version: str
    os: str
    device: str

    is_suspicious: bool
    suspicious_reason: str | None
    is_banned: bool | None = None
    created_at: datetime

    class Config:
        from_attributes = True
