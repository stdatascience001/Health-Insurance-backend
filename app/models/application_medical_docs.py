
import uuid

from sqlalchemy import Column, String, Integer, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship

from app.database.connection import Base


class ApplicationMedicalDocument(Base):
    __tablename__ = "application_medical_documents"

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    application_id = Column(
        UUID(as_uuid=True),
        ForeignKey("insurance_applications.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    policy_disease_id = Column(
        UUID(as_uuid=True),
        ForeignKey("policy_diseases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    file_name = Column(String(255), nullable=False)

    storage_key = Column(
        String(500),
        nullable=False,
        unique=True,
    )

    file_type = Column(String(100), nullable=False)

    file_size = Column(Integer, nullable=False)

    uploaded_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # Relationships
    application = relationship("InsuranceApplication")
    policy_disease = relationship("PolicyDisease")
