import uuid

from sqlalchemy import Column, String, Date, DateTime, ForeignKey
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

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    application = relationship(
        "InsuranceApplication",
        back_populates="dependent",
    )
