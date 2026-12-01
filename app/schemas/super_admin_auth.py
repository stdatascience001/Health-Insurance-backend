
from typing import Literal

from pydantic import BaseModel, EmailStr, Field


# Initial email and password login
class SuperAdminLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1)


# Response after successful password verification
class SuperAdminLoginChallengeResponse(BaseModel):
    message: str
    challenge_token: str
    available_methods: list[Literal["authenticator"]]
    setup_required: bool = False


# Select the MFA method
class SuperAdminMFASetupVerifyRequest(BaseModel):
    code: str = Field(pattern=r"^\d{6}$")

# Final successful login
class SuperAdminLoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"

# Verify Authenticator during subsequent logins
class SuperAdminMFAVerifyRequest(BaseModel):
    code: str = Field(pattern=r"^\d{6}$")