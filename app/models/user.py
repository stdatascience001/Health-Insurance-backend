import uuid
from sqlalchemy import Column, String, Boolean, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from app.database.connection import Base

class User(Base):
    __tablename__ = "users"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email = Column(String(150), unique=True, nullable=False)
    password_hash = Column(String(255),nullable=True)
    google_sub = Column(String(255), unique=True, nullable=True)
    role = Column(String(20), nullable=False, default= "customer")
    is_active = Column(Boolean, default=True, nullable=False)
    is_verified = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    is_deleted = Column(Boolean, default=False, nullable=False)

    # Account banning details
    is_banned = Column(Boolean, default=False, nullable=False)
    banned_at = Column(DateTime(timezone=True), nullable=True)
    banned_by = Column(UUID(as_uuid=True), ForeignKey("super_admins.id"), nullable=True,)
    ban_reason = Column(String(500), nullable=True)

    customer = relationship("Customer", back_populates="user", uselist=False)   
