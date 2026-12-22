import uuid

from sqlalchemy import Column, String, Numeric, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func

from app.database.connection import Base


class Payment(Base):
    __tablename__ = "payments"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    transaction_number = Column(String(50), unique=True, nullable=False, index=True)

    customer_id = Column(
        UUID(as_uuid=True), ForeignKey("customers.id"), nullable=False, index=True
    )

    application_id = Column(
        UUID(as_uuid=True),
        ForeignKey("insurance_applications.id"),
        nullable=False,
        index=True,
    )

    policy_id = Column(UUID(as_uuid=True), ForeignKey("policies.id"), nullable=True, unique=True)

    payment_gateway = Column(String(20), nullable=False,  default="stripe", server_default="stripe",)

    #Stripe identifiers
    stripe_session_id = Column(String(255), unique=True, nullable=True)

    stripe_payment_intent_id = Column(String(255), unique=True, nullable=True)

    # Paypal identifiers
    paypal_order_id = Column(String(255), nullable=True, unique=True)
    paypal_capture_id = Column(String(255), nullable=True, unique=True)
    
    amount = Column(Numeric(12, 2), nullable=False)

    currency = Column(String(3), nullable=False, default="INR", server_default="INR")

    status = Column(String(20), nullable=False, default="pending", server_default="pending")

    created_at = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=True,
    )

    paid_at = Column(DateTime(timezone=True), nullable=True)
