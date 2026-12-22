import uuid

from sqlalchemy import (Column, String, Date, DateTime, ForeignKey,Numeric, UniqueConstraint)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database.connection import Base

class PolicyMember(Base):
    __tablename__ = "policy_members"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    policy_id = Column(UUID(as_uuid=True), ForeignKey("policies.id"), nullable=False)

    application_dependent_id = Column(UUID(as_uuid=True),ForeignKey("application_dependents.id"),nullable=True)

    application_family_member_id = Column(
    UUID(as_uuid=True),
    ForeignKey("application_family_members.id"),
    nullable=True,
    unique=True,
    )

    full_name = Column(String(150), nullable=False)
    date_of_birth = Column(Date, nullable=False)
    gender = Column(String(20), nullable=False)

    relationship_type = Column(String(50), nullable=False)

    premium_amount = Column(Numeric(10, 2), nullable=False)
    disease_premium = Column(Numeric(10, 2), nullable=False, default=0)
    coverage_amount = Column(Numeric(12, 2), nullable=False)

    underwriting_status = Column( String(30),nullable=False, default="approved")

    created_at = Column(DateTime(timezone=True),server_default=func.now())

    policy = relationship("Policy", back_populates="members")
    application_dependent = relationship("ApplicationDependent")
    application_family_member = relationship(
    "ApplicationFamilyMember" )

    __table_args__ = (
        UniqueConstraint(
            "application_dependent_id",
            name="uq_policy_members_application_dependent"
        ),
    )
