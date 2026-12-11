
import uuid

from sqlalchemy import (Column,String,DateTime,ForeignKey,Numeric,Boolean, Integer)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship

from app.database.connection import Base


class PolicyDisease(Base):
    __tablename__ = "policy_diseases"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    policy_id = Column(UUID(as_uuid=True),ForeignKey("policies.id"),nullable=True,)
    disease_name = Column(String(150), nullable=False)
    other_disease_description = Column(String(500),nullable=True,)
    is_other_disease = Column(Boolean,nullable=False,default=False,server_default="false",)
    premium_increase_percentage = Column(Numeric(5, 2),nullable=False,default=2.00,)
    waiting_period_months = Column(Integer, nullable=False, default=36, server_default="36")
    disease_id = Column(UUID(as_uuid=True), ForeignKey("diseases.id"), nullable=True)
    application_id = Column(UUID(as_uuid=True), ForeignKey("insurance_applications.id"), nullable=True)
    created_at = Column(DateTime(timezone=True),server_default=func.now(),)

    # Relationship with Policy
    policy = relationship("Policy", back_populates="diseases")
    # Relationship with Insurance Application
    application = relationship("InsuranceApplication", back_populates="diseases")
    # Relationship with Disease
    disease = relationship("Disease", back_populates="policy_diseases")

    application_dependent_id = Column( UUID(as_uuid=True), ForeignKey("application_dependents.id"), nullable=True)
    family_member_id = Column(UUID(as_uuid=True), ForeignKey("application_family_members.id", ondelete="CASCADE"), nullable=True)
    application_family_member = relationship("ApplicationFamilyMember", back_populates="policy_diseases")
    application_dependent = relationship("ApplicationDependent", back_populates="policy_diseases")

    
