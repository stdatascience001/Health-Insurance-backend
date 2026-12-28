import os
import uuid
from decimal import Decimal, ROUND_HALF_UP

import stripe
from sqlalchemy.orm import Session

from app.core.stripe_config import STRIPE_SECRET_KEY
from app.models.payment import Payment

from app.service.paypal_service import (
    create_paypal_order,
    get_paypal_order,
    get_paypal_approval_url,
)

FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:5173")


def create_checkout_session(
    db: Session,
    application,
    customer_id,
):
    if application.status != "approved":
        raise ValueError("Only approved applications can be paid.")

    if application.customer_id != customer_id:
        raise ValueError("You are not authorized to pay for this application.")

    amount = Decimal(str(application.premium_amount))

    if amount <= 0:
        raise ValueError("Invalid payment amount.")

    # Prevent creating another checkout for an existing pending payment.
    payment = (
        db.query(Payment)
        .filter(
            Payment.application_id == application.id,
            Payment.customer_id == customer_id,
            Payment.payment_gateway == "stripe",
            Payment.status == "pending",
        )
        .first()
    )

    if payment and payment.stripe_session_id:
        try:
            session = stripe.checkout.Session.retrieve(payment.stripe_session_id)
            if session.status == "open":
                return session.url
        except stripe.StripeError:
            pass

    if not payment:
        payment = Payment(
            transaction_number=f"TXN-{uuid.uuid4().hex[:16].upper()}",
            customer_id=customer_id,
            application_id=application.id,
            payment_gateway="stripe",
            amount=amount,
            currency="INR",
            status="pending",
        )
        db.add(payment)
        db.flush()
    try:
        session = stripe.checkout.Session.create(
            allowed_payment_method_types=["card"],
            mode="payment",
            line_items=[
                {
                    "price_data": {
                        "currency": "inr",
                        "product_data": {
                            "name": "Health Insurance Premium",
                        },
                        "unit_amount": int(amount * 100),
                    },
                    "quantity": 1,
                }
            ],
            metadata={
                "payment_id": str(payment.id),
                "application_id": str(application.id),
            },
            success_url=(
                f"{FRONTEND_URL}/payment/success" "?session_id={CHECKOUT_SESSION_ID}"
            ),
            cancel_url=f"{FRONTEND_URL}/payment/cancel",
        )

        payment.stripe_session_id = session.id
        db.commit()
        db.refresh(payment)

        return session.url

    except Exception:
        db.rollback()
        raise


async def create_paypal_checkout_order(
    db: Session,
    application,
    customer_id,
):
    if application.status != "approved":
        raise ValueError("Only approved applications can be paid.")

    if application.customer_id != customer_id:
        raise ValueError("You are not authorized to pay for this application.")

    # Original application premium is always in INR.
    inr_amount = Decimal(str(application.premium_amount))

    if inr_amount <= 0:
        raise ValueError("Invalid payment amount.")

    # Read the temporary INR-to-USD conversion rate.
    conversion_rate = Decimal(os.getenv("PAYPAL_INR_TO_USD_RATE", "0"))

    if conversion_rate <= 0:
        raise ValueError("Invalid PayPal INR-to-USD conversion rate.")

    # Convert INR to USD and round to two decimal places.
    usd_amount = (inr_amount * conversion_rate).quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP,
    )

    if usd_amount <= 0:
        raise ValueError("Converted PayPal payment amount is invalid.")

    # Find an existing pending PayPal payment.
    payment = (
        db.query(Payment)
        .filter(
            Payment.application_id == application.id,
            Payment.customer_id == customer_id,
            Payment.payment_gateway == "paypal",
            Payment.status == "pending",
        )
        .first()
    )
    if payment and payment.paypal_order_id:
        if payment.currency != "USD" or Decimal(str(payment.amount)) != usd_amount:
            raise ValueError(
                "Existing PayPal order has a different amount or currency. "
                "Please resolve the previous payment first."
            )

        try:
            order = await get_paypal_order(payment.paypal_order_id)
            order_status = order.get("status")

            if order_status in ("CREATED", "PAYER_ACTION_REQUIRED"):
                approval_url = get_paypal_approval_url(order)

                if not approval_url:
                    raise ValueError("Paypal approval URL not found.")
                return approval_url

            # Payment is already completed.
            elif order_status == "COMPLETED":
                raise ValueError("This PayPal payment has already been completed.")

            # Customer has approved payment.
            elif order_status == "APPROVED":
                raise ValueError(
                    "PayPal payment is already approved. "
                    "Please complete the existing capture workflow."
                )

            # Previous order was voided.
            elif order_status == "VOIDED":
                payment.paypal_order_id = None
                db.flush()
            else:
                raise ValueError(
                    f"Existing PayPal order has unsupported status: " f"{order_status}"
                )

        except Exception as e:
            if not hasattr(e, "response") or e.response.status_code != 404:
                raise
            payment.paypal_order_id = None
            db.flush()

    if not payment:
        payment = Payment(
            transaction_number=f"TXN-{uuid.uuid4().hex[:16].upper()}",
            customer_id=customer_id,
            application_id=application.id,
            payment_gateway="paypal",
            amount=usd_amount,
            currency="USD",
            status="pending",
        )

        db.add(payment)
        db.flush()
    else:
        # Update an existing pending record that has no PayPal order yet.
        payment.amount = usd_amount
        payment.currency = "USD"

    try:
        order = await create_paypal_order(
            amount=usd_amount,
            currency="USD",
            transaction_number=payment.transaction_number,
            payment_id=str(payment.id),
        )

        payment.paypal_order_id = order["id"]

        approval_url = next(
            (
                link["href"]
                for link in order.get("links", [])
                if link.get("rel") in ("approve", "payer-action")
            ),
            None,
        )

        if not approval_url:
            raise ValueError("PayPal approval URL not found.")

        db.commit()
        db.refresh(payment)

        return approval_url

    except Exception:
        db.rollback()
        raise
