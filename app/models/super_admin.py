import uuid
from sqlalchemy import BigInteger

from sqlalchemy import Column, String, Boolean, DateTime, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func

from app.database.connection import Base


class SuperAdmin(Base):
    __tablename__ = "super_admins"

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    full_name = Column(
        String(150),
        nullable=False,
    )

    email = Column(
        String(255),
        nullable=False,
        unique=True,
        index=True,
    )

    password_hash = Column(
        String(255),
        nullable=False,
    )

    role = Column(
        String(30),
        nullable=False,
        default="super_admin",
        server_default="super_admin",
    )

    is_active = Column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
    )

    # Authenticator MFA
    totp_secret = Column(
        Text,
        nullable=True,
    )

    is_totp_enabled = Column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
    )

    last_totp_counter = Column(
        BigInteger,
        nullable=True,
    )

    # Recovery codes (hashed values stored here)
    recovery_codes = Column(
        Text,
        nullable=True,
    )

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
