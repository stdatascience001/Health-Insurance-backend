from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

PaymentGateway = Literal["stripe", "paypal"]

PaymentMethodType = Literal[
    "new_card",
    "saved_card",
    "paypal",
]

PaymentStatus = Literal[
    "pending",
    "processing",
    "succeeded",
    "failed",
    "cancelled",
    "refunded",
]


# Stripe Payment Schemas
class StripePaymentCreate(BaseModel):
    application_id: UUID

    # Optional existing saved card reference
    saved_payment_method_id: UUID | None = None

    # Customer explicitly agrees to save the new card
    save_payment_method: bool = False


class StripeSetupIntentResponse(BaseModel):
    client_secret: str


# PayPal Payment Schemas
class PayPalOrderCreate(BaseModel):
    application_id: UUID

class PayPalCaptureRequest(BaseModel):
    payment_id: UUID


# Payment Response
class PaymentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    application_id: UUID
    customer_id: UUID
    policy_id: UUID | None = None

    payment_gateway: PaymentGateway
    payment_method_type: PaymentMethodType

    amount: Decimal
    currency: str
    status: PaymentStatus

    gateway_payment_id: str | None = None
    gateway_order_id: str | None = None

    failure_reason: str | None = None
    paid_at: datetime | None = None
    created_at: datetime


# Saved Payment Method Schemas
class SavedPaymentMethodResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    payment_gateway: PaymentGateway
    method_type: str

    card_brand: str | None = None
    card_last_four: str | None = None

    card_exp_month: int | None = None
    card_exp_year: int | None = None

    is_default: bool
    is_active: bool
    created_at: datetime

# Payment History
class PaymentHistoryResponse(BaseModel):
    payments: list[PaymentResponse]
    total: int
