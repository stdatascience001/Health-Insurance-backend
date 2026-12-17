
import uuid

from sqlalchemy import Column, String, DateTime, ForeignKey, Index
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func

from app.database.connection import Base


class AccountSecurityAction(Base):
    __tablename__ = "account_security_actions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    # Account being banned or reinstated
    target_user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    target_email = Column(String(150), nullable=False)
    target_role = Column(String(30), nullable=False)

    # Super Admin performing the action
    performed_by_super_admin_id = Column(
        UUID(as_uuid=True),
        ForeignKey("super_admins.id", ondelete="SET NULL"),
        nullable=True,
    )

    action_type = Column(String(30), nullable=False)
    reason = Column(String(500), nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    __table_args__ = (
        Index(
            "ix_account_security_actions_target_user_id",
            "target_user_id",
        ),
        Index(
            "ix_account_security_actions_created_at",
            "created_at",
        ),
    )
