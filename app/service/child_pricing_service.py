from datetime import date, timedelta
from decimal import Decimal
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.child_pricing_category import ChildPricingCategory
from app.models.child_age_band_rule import ChildAgeBandRule
from app.models.application_dependent import ApplicationDependent
from app.models.insurance_application import InsuranceApplication
from app.models.policy import Policy


def calculate_age(date_of_birth: date, effective_date: date) -> int:
    """
    Calculate the child's age on the policy effective date.
    """
    age = effective_date.year - date_of_birth.year

    if (effective_date.month, effective_date.day) < (
        date_of_birth.month,
        date_of_birth.day,
    ):
        age -= 1

    return age


def calculate_child_premium(
    db: Session,
    date_of_birth: date,
    inclusion_category: str,
    effective_date: date,
) -> Decimal:
    """
    Calculate the child's annual premium using the configured
    pricing category and compounded age-band increases.
    """

    age = calculate_age(date_of_birth, effective_date)

    if age < 6 and inclusion_category != "initially_included":
        raise ValueError("Children below 6 years must be initially included.")

    # Children below age 6 are included in the family premium.
    if age < 6:
        return Decimal("0.00")

    # Retrieve the applicable pricing category.
    pricing_category = (
        db.query(ChildPricingCategory)
        .filter(
            ChildPricingCategory.category == inclusion_category,
            ChildPricingCategory.is_active.is_(True),
        )
        .first()
    )

    if not pricing_category:
        raise ValueError(
            f"Active child pricing category not found: {inclusion_category}"
        )

    premium = Decimal(pricing_category.base_premium)

    # Retrieve all active age-band rules.
    age_rules = (
        db.query(ChildAgeBandRule)
        .filter(ChildAgeBandRule.is_active.is_(True))
        .order_by(ChildAgeBandRule.min_age.asc())
        .all()
    )

    if not age_rules:
        raise ValueError("No active child age-band rules found.")

    # Apply each increase when the child enters a new age band.
    for rule in age_rules:
        if age >= rule.min_age:
            increase = Decimal(rule.increase_percentage) / Decimal("100")

            premium = premium * (Decimal("1") + increase)

    return premium.quantize(Decimal("0.01"))


def was_child_previously_covered(
    db: Session,
    customer_id,
    full_name: str,
    date_of_birth: date,
) -> bool:
    """
    Check whether this child was previously covered as an
    initially included dependent under an issued policy.
    """

    try:
        sixth_birthday = date_of_birth.replace(year=date_of_birth.year + 6)
    except ValueError:
        sixth_birthday = date(date_of_birth.year + 6, 2, 28)

    previous_policy = (
        db.query(Policy)
        .join(
            InsuranceApplication,
            Policy.application_id == InsuranceApplication.id,
        )
        .join(
            ApplicationDependent,
            ApplicationDependent.application_id == InsuranceApplication.id,
        )
        .filter(
            InsuranceApplication.customer_id == customer_id,
            InsuranceApplication.status == "approved",
            func.lower(func.trim(ApplicationDependent.full_name))
            == full_name.strip().lower(),
            ApplicationDependent.date_of_birth == date_of_birth,
            ApplicationDependent.inclusion_category == "initially_included",
            Policy.start_date <= sixth_birthday - timedelta(days=1),
            Policy.end_date >= sixth_birthday - timedelta(days=1),
        )
        .first()
    )

    return previous_policy is not None
