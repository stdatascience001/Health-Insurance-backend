
import uuid

from sqlalchemy import Column, Integer, Numeric, Boolean, DateTime
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func

from app.database.connection import Base


class ChildAgeBandRule(Base):
    __tablename__ = "child_age_band_rules"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    min_age = Column(Integer, nullable=False)
    max_age = Column(Integer, nullable=True)

    increase_percentage = Column(Numeric(5, 2), nullable=False, default=0)

    is_active = Column(Boolean, default=True, nullable=False)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
