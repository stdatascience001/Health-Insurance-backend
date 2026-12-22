# This ensures that if Stripe or PayPal sends the same webhook multiple times, we don't accidentally process the same event twice.
import uuid

from sqlalchemy import (
    Column,
    String,
    DateTime,
    Boolean,
    JSON,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func

from app.database.connection import Base


class PaymentWebhookEvent(Base):
    __tablename__ = "payment_webhook_events"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    payment_gateway = Column(String(20), nullable=False)
    event_id = Column(String(255), nullable=False)
    event_type = Column(String(150), nullable=False)

    payload = Column(JSON, nullable=True)

    is_processed = Column(Boolean, default=False, nullable=False)

    processing_error = Column(String(500), nullable=True)

    received_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    processed_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        UniqueConstraint(
            "payment_gateway",
            "event_id",
            name="uq_payment_gateway_event",
        ),
    )
