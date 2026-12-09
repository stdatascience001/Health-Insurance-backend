
import uuid

from sqlalchemy import Column, Integer, Boolean, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.database.connection import Base


class PlanFamilyConfig(Base):
    # This stores the family-specific configuration for each Family Insurance plan.
    __tablename__ = "plan_family_configs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    plan_id = Column(UUID(as_uuid=True), ForeignKey("plans.id"), nullable=False, unique=True)

    min_members = Column(Integer, nullable=False, default=2)
    max_members = Column(Integer, nullable=False)

    coverage_type = Column(String(50), nullable=False, default="individual_per_member")

    is_active = Column(Boolean, default=True, nullable=False)

    plan = relationship("Plan", back_populates="family_config")