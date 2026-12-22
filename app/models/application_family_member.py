
import uuid

from sqlalchemy import Column, Date, DateTime, ForeignKey, String, Numeric
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship

# Use the same Base import as your existing ApplicationDependent model.
from app.database.connection import Base


class ApplicationFamilyMember(Base):
    __tablename__ = "application_family_members"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    application_id = Column(
        UUID(as_uuid=True),
        ForeignKey("insurance_applications.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    full_name = Column(String(150), nullable=False)
    date_of_birth = Column(Date, nullable=False)
    gender = Column(String(20), nullable=False)
    relationship_type = Column(String(50), nullable=False)

    premium_amount = Column(Numeric(10, 2), nullable=False, default=0)
    disease_premium = Column(Numeric(10, 2), nullable=False, default=0)
    coverage_amount = Column(Numeric(12, 2), nullable=False, default=0)
    underwriting_status = Column(
        String(30),
        nullable=False,
        default="pending",
    )

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    #Relationship 
    application = relationship("InsuranceApplication", back_populates="family_members")
    policy_diseases = relationship("PolicyDisease", back_populates="application_family_member", cascade="all, delete-orphan")
