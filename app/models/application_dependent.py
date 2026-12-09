import uuid

from sqlalchemy import Column, String, Date, DateTime, ForeignKey, Numeric
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database.connection import Base


class ApplicationDependent(Base):
    __tablename__ = "application_dependents"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    application_id = Column(
        UUID(as_uuid=True),
        ForeignKey("insurance_applications.id"),
        nullable=False,
        unique=True,
    )

    full_name = Column(String(150), nullable=False)
    date_of_birth = Column(Date, nullable=False)
    gender = Column(String(20), nullable=False)

    inclusion_category = Column(String(30), nullable=False)

    #Family insurance fields
    relationship_type = Column(String(50), nullable=True)

    premium_amount = Column(Numeric(10,2), nullable=True)
    coverage_amount = Column(Numeric(12,2), nullable=True)
    underwriting_status = Column(String(30),nullable=False, default="pending",server_default="pending")
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    application = relationship("InsuranceApplication", back_populates="dependents")
    policy_diseases = relationship("PolicyDisease", back_populates="application_dependent")
