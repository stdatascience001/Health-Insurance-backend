import uuid

from sqlalchemy import Column, String, Integer, Text, Boolean, ForeignKey, Numeric
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.database.connection import Base


class PlanIllnessCoverage(Base):
    __tablename__ = "plan_illness_coverages"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    plan_id = Column(UUID(as_uuid=True), ForeignKey("plans.id"), nullable=False)

    illness_name = Column(String(200), nullable=False)
    category = Column(String(50), nullable=False, default="general")
    is_covered = Column(Boolean, default=True, nullable=False)
    
    coverage_limit = Column(Numeric(12, 2), nullable=True)
    waiting_period_months = Column(Integer, nullable=True)
    notes = Column(Text, nullable=True)

    plan = relationship("Plan", back_populates="illness_coverages")
