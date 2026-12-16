import uuid
from sqlalchemy import (
    Column,
    String,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func

from app.database.connection import Base


class LoginActivity(Base):
    __tablename__ = "login_activities"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    # Account information: Which registered account attempted login
    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    super_admin_id = Column(
        UUID(as_uuid=True),
        ForeignKey("super_admins.id", ondelete="SET NULL"),
        nullable=True,
    )

    email = Column(String(150), nullable=False, index=True)

    # Authentication information
    auth_method = Column(String(30), nullable=False)
    # Examples: password, google, mobile_otp

    status = Column(String(20), nullable=False)
    # Values: success, failed

    failure_reason = Column(String(500), nullable=True)

    # Device and network information
    ip_address = Column(String(45), nullable=True)
    user_agent = Column(
        String(1000), nullable=True
    )  # browser, operating system, and device information used when someone attempts to log in.

    # Security monitoring
    is_suspicious = Column(Boolean, default=False, server_default="false", nullable=False)
    suspicious_reason = Column(String(500), nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    __table_args__ = (
        Index("ix_login_activities_created_at", "created_at"),
        Index("ix_login_activities_user_id_created_at", "user_id", "created_at"),
    )
