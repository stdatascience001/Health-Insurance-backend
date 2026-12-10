
import uuid

from sqlalchemy import Column, Integer, String, Boolean, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.database.connection import Base


class PlanEligibleRelationship(Base):
    # This stores the relationships permitted by each Family Insurance plan.
    __tablename__ = "plan_eligible_relationships" 

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    plan_id = Column(UUID(as_uuid=True),ForeignKey("plans.id"),nullable=False)

    relationship_type = Column(String(50), nullable=False)

    min_age = Column(Integer, nullable=True)
    max_age = Column(Integer, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)

    plan = relationship("Plan",back_populates="eligible_relationships")
