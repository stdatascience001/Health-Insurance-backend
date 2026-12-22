import calendar
import logging
from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import UUID

import stripe

from fastapi import APIRouter, Depends, HTTPException, Request, Body
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.core.stripe_config import STRIPE_WEBHOOK_SECRET

from app.models.payment import Payment    
from app.models.insurance_application import InsuranceApplication
from app.models.policy import Policy
from app.models.policy_member import PolicyMember
from app.service.paypal_service import capture_paypal_order

from app.models.user import User
from app.models.customer import Customer
from app.core.dependency import get_current_user

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/payments", tags=["Payments"])


def add_months(source_date: date, months: int) -> date:
    month = source_date.month - 1 + months
    year = source_date.year + month // 12
    month = month % 12 + 1

    day = min(
        source_date.day,
        calendar.monthrange(year, month)[1],
    )

    return date(year, month, day)


def finalize_paid_payment(
    db: Session, payment: Payment, application: InsuranceApplication
):
    # Handle duplicate payment processing
    if payment.status == "paid" and payment.policy_id:
        return {
            "message": "Payment already processed.",
            "payment_id": str(payment.id),
            "policy_id": str(payment.policy_id),
        }

    existing_policy = (
        db.query(Policy).filter(Policy.application_id == application.id).first()
    )

    if existing_policy:
        payment.status = "paid"
        payment.policy_id = existing_policy.id
        payment.paid_at = datetime.now(timezone.utc)

        db.commit()

        return {
            "message": "Policy already exists.",
            "payment_id": str(payment.id),
            "policy_id": str(existing_policy.id),
        }

    # Calculate policy dates
    start_date = date.today()

    end_date = add_months(
        start_date,
        application.duration_months,
    )

    # Calculate approved premium breakdown
    disease_premium = Decimal(str(application.disease_premium or 0))

    final_premium = Decimal(str(application.premium_amount))

    base_premium = final_premium - disease_premium

    if base_premium < 0:
        raise ValueError("Invalid application premium breakdown.")

    policy = Policy(
        policy_number=f"POL-{payment.transaction_number}",
        application_id=application.id,
        customer_id=application.customer_id,
        plan_id=application.plan_id,
        base_premium=base_premium,
        disease_premium=disease_premium,
        premium_amount=final_premium,
        coverage_amount=application.coverage_amount,
        start_date=start_date,
        end_date=end_date,
        status="active",
    )

    db.add(policy)
    db.flush()

    # Transfer child dependents
    for dependent in application.dependents:
        dependent_diseases = [
            disease
            for disease in application.diseases
            if disease.application_dependent_id == dependent.id
        ]

        dependent_disease_premium = (
            Decimal(str(dependent.premium_amount or 0))
            * Decimal("0.02")
            * len(dependent_diseases)
        ).quantize(Decimal("0.01"))

        member = PolicyMember(
            policy_id=policy.id,
            application_dependent_id=dependent.id,
            full_name=dependent.full_name,
            date_of_birth=dependent.date_of_birth,
            gender=dependent.gender,
            relationship_type=dependent.relationship_type or "child",
            premium_amount=dependent.premium_amount,
            disease_premium=dependent_disease_premium,
            coverage_amount=dependent.coverage_amount,
            underwriting_status=dependent.underwriting_status,
        )

        db.add(member)

    # Transfer family members
    for family_member in application.family_members:
        member = PolicyMember(
            policy_id=policy.id,
            application_family_member_id=family_member.id,
            full_name=family_member.full_name,
            date_of_birth=family_member.date_of_birth,
            gender=family_member.gender,
            relationship_type=family_member.relationship_type,
            premium_amount=family_member.premium_amount,
            disease_premium=family_member.disease_premium,
            coverage_amount=family_member.coverage_amount,
            underwriting_status=family_member.underwriting_status,
        )

        db.add(member)

    # Transfer disease records to policy
    for disease_record in application.diseases:
        disease_record.policy = policy
        disease_record.application = None

    db.flush()

    # Update payment
    payment.status = "paid"
    payment.policy_id = policy.id
    payment.paid_at = datetime.now(timezone.utc)

    db.commit()

    return {
        "message": "Payment verified and policy issued successfully.",
        "payment_id": str(payment.id),
        "policy_id": str(policy.id),
        "policy_number": policy.policy_number,
    }


@router.post("/webhook")
async def stripe_webhook(
    request: Request,
    db: Session = Depends(get_db),
):
    payload = await request.body()
    signature = request.headers.get("stripe-signature")

    if not STRIPE_WEBHOOK_SECRET:
        raise HTTPException(
            status_code=500,
            detail="Stripe webhook secret is not configured.",
        )

    # 1. Verify Stripe webhook signature
    try:
        event = stripe.Webhook.construct_event(
            payload,
            signature,
            STRIPE_WEBHOOK_SECRET,
        )
    except (ValueError, stripe.SignatureVerificationError):
        raise HTTPException(
            status_code=400,
            detail="Invalid Stripe webhook signature.",
        )

    # 2. Handle successful Checkout Session
    if event["type"] != "checkout.session.completed":
        return {"message": "Event ignored."}

    session = event["data"]["object"]

    # Convert StripeObject into a normal Python dictionary
    session_data = session.to_dict()

    if session.payment_status != "paid":
        return {"message": "Payment is not completed."}

    metadata = session_data.get("metadata") or {}
    payment_id = metadata.get("payment_id")
    print("WEBHOOK METADATA:", metadata)
    print("WEBHOOK PAYMENT ID:", payment_id)

    if not payment_id:
        raise HTTPException(
            status_code=400,
            detail="Payment ID missing from Stripe metadata.",
        )

    try:
        # 3. Lock payment row to prevent duplicate processing
        payment = (
            db.query(Payment)
            .filter(Payment.id == UUID(payment_id))
            .with_for_update()
            .first()
        )

        if not payment:
            raise HTTPException(
                status_code=404,
                detail="Payment record not found.",
            )

        if payment.payment_gateway != "stripe":
            raise HTTPException(
                status_code=400,
                detail="Invalid payment gateway.",
            )

        if payment.stripe_session_id != session_data.get("id"):
            raise HTTPException(
                status_code=400,
                detail="Stripe session does not match payment.",
            )

        # 4. Verify payment amount and currency
        expected_amount = int(Decimal(str(payment.amount)) * 100)

        if session_data.get("amount_total") != expected_amount:
            raise HTTPException(
                status_code=400,
                detail="Payment amount does not match.",
            )

        session_currency = session_data.get("currency") or ""

        if session_currency.lower() != payment.currency.lower():
            raise HTTPException(
                status_code=400,
                detail="Payment currency does not match.",
            )

        # 5. Load approved application
        application = (
            db.query(InsuranceApplication)
            .filter(
                InsuranceApplication.id == payment.application_id,
                InsuranceApplication.customer_id == payment.customer_id,
            )
            .with_for_update()
            .first()
        )

        if not application:
            raise HTTPException(
                status_code=404,
                detail="Insurance application not found.",
            )

        if application.status != "approved":
            raise HTTPException(
                status_code=400,
                detail="Application is not approved.",
            )

        # 6. Handle duplicate webhook delivery
        if payment.status == "paid" and payment.policy_id:
            return {
                "message": "Payment already processed.",
                "policy_id": str(payment.policy_id),
            }

        existing_policy = (
            db.query(Policy).filter(Policy.application_id == application.id).first()
        )

        if existing_policy:
            payment.status = "paid"
            payment.policy_id = existing_policy.id
            payment.stripe_payment_intent_id = (
                session_data.get("payment_intent")
                if isinstance(session_data.get("payment_intent"), str)
                else None
            )
            payment.paid_at = datetime.now(timezone.utc)

            db.commit()

            return {
                "message": "Policy already exists.",
                "policy_id": str(existing_policy.id),
            }

        # 7. Calculate policy dates
        start_date = date.today()

        end_date = add_months(
            start_date,
            application.duration_months,
        )

        # 8. Use approved application premium values
        disease_premium = Decimal(str(application.disease_premium or 0))

        final_premium = Decimal(str(application.premium_amount))

        base_premium = final_premium - disease_premium

        if base_premium < 0:
            raise ValueError("Invalid application premium breakdown.")

        policy = Policy(
            policy_number=f"POL-{payment.transaction_number}",
            application_id=application.id,
            customer_id=application.customer_id,
            plan_id=application.plan_id,
            base_premium=base_premium,
            disease_premium=disease_premium,
            premium_amount=final_premium,
            coverage_amount=application.coverage_amount,
            start_date=start_date,
            end_date=end_date,
            status="active",
        )

        db.add(policy)
        db.flush()

        # 9. Transfer child dependents
        for dependent in application.dependents:

            dependent_diseases = [
                disease
                for disease in application.diseases
                if disease.application_dependent_id == dependent.id
            ]

            # ApplicationDependent currently has no disease_premium
            # field, so apply the existing 2% per-disease rule.
            dependent_disease_premium = (
                Decimal(str(dependent.premium_amount or 0))
                * Decimal("0.02")
                * len(dependent_diseases)
            ).quantize(Decimal("0.01"))

            member = PolicyMember(
                policy_id=policy.id,
                application_dependent_id=dependent.id,
                full_name=dependent.full_name,
                date_of_birth=dependent.date_of_birth,
                gender=dependent.gender,
                relationship_type=(dependent.relationship_type or "child"),
                premium_amount=dependent.premium_amount,
                disease_premium=dependent_disease_premium,
                coverage_amount=dependent.coverage_amount,
                underwriting_status=dependent.underwriting_status,
            )

            db.add(member)

        # 10. Transfer family members
        for family_member in application.family_members:

            member = PolicyMember(
                policy_id=policy.id,
                application_family_member_id=family_member.id,
                full_name=family_member.full_name,
                date_of_birth=family_member.date_of_birth,
                gender=family_member.gender,
                relationship_type=family_member.relationship_type,
                premium_amount=family_member.premium_amount,
                disease_premium=family_member.disease_premium,
                coverage_amount=family_member.coverage_amount,
                underwriting_status=family_member.underwriting_status,
            )

            db.add(member)

        # 11. Transfer disease records to policy
        for disease_record in application.diseases:
            disease_record.policy = policy
            disease_record.application = None

        db.flush()

        # 12. Update payment details
        payment.status = "paid"
        payment.policy_id = policy.id

        payment_intent = session_data.get("payment_intent")

        payment.stripe_payment_intent_id = (
            payment_intent
            if isinstance(payment_intent, str)
            else payment_intent.get("id") if isinstance(payment_intent, dict) else None
        )

        payment.paid_at = datetime.now(timezone.utc)

        # 13. Commit payment, policy, members and diseases together
        db.commit()

        return {
            "message": "Payment verified and policy issued successfully.",
            "payment_id": str(payment.id),
            "policy_id": str(policy.id),
            "policy_number": policy.policy_number,
        }

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()

        logger.exception(
            "Stripe webhook failed while processing payment ID: %s",
            payment_id,
        )

        raise HTTPException(
            status_code=500,
            detail="Unable to process payment and issue policy.",
        )

@router.post("/paypal/capture")
async def paypal_capture_payment(
    order_id: str = Body(..., embed=True),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        # 1. Identify the logged-in customer
        customer = (
            db.query(Customer).filter(Customer.user_id == current_user.id).first()
        )

        if not customer:
            raise HTTPException(
                status_code=404,
                detail="Customer profile not found.",
            )

        # 2. Find the pending PayPal payment
        payment = (
            db.query(Payment)
            .filter(
                Payment.paypal_order_id == order_id,
                Payment.customer_id == customer.id,
                Payment.payment_gateway == "paypal",
            )
            .with_for_update()
            .first()
        )

        if not payment:
            raise HTTPException(
                status_code=404,
                detail="PayPal payment not found.",
            )

        # 3. Handle duplicate capture requests
        if payment.status == "paid" and payment.policy_id:
            return {
                "message": "Payment already processed.",
                "payment_id": str(payment.id),
                "policy_id": str(payment.policy_id),
            }

        # 4. Verify the associated insurance application
        application = (
            db.query(InsuranceApplication)
            .filter(
                InsuranceApplication.id == payment.application_id,
                InsuranceApplication.customer_id == customer.id,
            )
            .with_for_update()
            .first()
        )

        if not application:
            raise HTTPException(
                status_code=404,
                detail="Insurance application not found.",
            )

        if application.status != "approved":
            raise HTTPException(
                status_code=400,
                detail="Application is not approved.",
            )

        # 5. Capture PayPal order
        capture_response = await capture_paypal_order(order_id)

        # 6. Verify PayPal order status
        if capture_response.get("status") != "COMPLETED":
            raise HTTPException(
                status_code=400,
                detail="PayPal payment has not been completed.",
            )

        purchase_units = capture_response.get("purchase_units", [])

        if not purchase_units:
            raise HTTPException(
                status_code=400,
                detail="PayPal purchase details not found.",
            )

        captures = purchase_units[0].get("payments", {}).get("captures", [])

        if not captures:
            raise HTTPException(
                status_code=400,
                detail="PayPal capture details not found.",
            )

        capture = captures[0]

        if capture.get("status") != "COMPLETED":
            raise HTTPException(
                status_code=400,
                detail="PayPal capture was not completed.",
            )

        # 7. Verify amount and currency
        captured_amount = Decimal(str(capture["amount"]["value"]))

        captured_currency = capture["amount"]["currency_code"]

        if captured_amount != Decimal(str(payment.amount)):
            raise HTTPException(
                status_code=400,
                detail="PayPal payment amount does not match.",
            )

        if captured_currency.upper() != payment.currency.upper():
            raise HTTPException(
                status_code=400,
                detail="PayPal payment currency does not match.",
            )

        # 8. Save PayPal capture ID
        payment.paypal_capture_id = capture["id"]

        # 9. Issue policy using shared function
        result = finalize_paid_payment(
            db=db,
            payment=payment,
            application=application,
        )

        return result

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()

        logger.exception(
            "PayPal capture failed for order ID: %s",
            order_id,
        )

        raise HTTPException(
            status_code=500,
            detail="Unable to capture PayPal payment and issue policy.",
        )
