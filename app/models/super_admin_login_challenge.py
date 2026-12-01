
import uuid

from sqlalchemy import (
    Column,
    Boolean,
    DateTime,
    Integer,
    ForeignKey,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func

from app.database.connection import Base


class SuperAdminLoginChallenge(Base):
    __tablename__ = "super_admin_login_challenges"

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    super_admin_id = Column(
        UUID(as_uuid=True),
        ForeignKey("super_admins.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Overall failed MFA verification attempts
    attempts = Column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )

    is_used = Column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
    )

    expires_at = Column(
        DateTime(timezone=True),
        nullable=False,
    )

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
