
import uuid

from sqlalchemy import (
    Column,
    String,
    Boolean,
    Integer,
    DateTime,
    ForeignKey,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func

from app.database.connection import Base


class SavedPaymentMethod(Base):
    __tablename__ = "saved_payment_methods"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    customer_id = Column(
        UUID(as_uuid=True),
        ForeignKey("customers.id"),
        nullable=False,
        index=True,
    )

    payment_gateway = Column(String(20), nullable=False)

    # Stripe customer and payment method references
    gateway_customer_id = Column(String(255), nullable=True)
    gateway_payment_method_id = Column(String(255), nullable=True)

    # card or paypal_preference
    method_type = Column(String(30), nullable=False)

    card_brand = Column(String(30), nullable=True)
    card_last_four = Column(String(4), nullable=True)

    card_exp_month = Column(Integer, nullable=True)
    card_exp_year = Column(Integer, nullable=True)

    is_default = Column(Boolean, default=False, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    __table_args__ = (
        UniqueConstraint(
            "payment_gateway",
            "gateway_payment_method_id",
            name="uq_gateway_payment_method",
        ),
    )
