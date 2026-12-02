
from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from dateutil.relativedelta import relativedelta
from fastapi import HTTPException
from pydantic import ValidationError

from app.models.plan import Plan
from app.models.plan_pricing_rule import PlanPricingRule
from app.routers.insurance_application import calculate_age, create_application
from app.schemas.insurance_application import (
    InsuranceApplicationCreate,
    InsuranceApplicationReview,
)


def get_valid_application_data():
    return {
        "plan_id": uuid4(),
        "coverage_amount": Decimal("500000"),
        "premium_frequency": "annual",
        "date_of_birth": date(1995, 5, 15),
        "gender": "Male",
        "address": "Delhi, India",
        "nominee_name": "Jane Smith",
        "nominee_relationship": "Spouse",
        "nominee_dob": date(1997, 8, 20),
        "nominee_phone": "9876543210",
        "medical_history": None,
    }


def test_application_with_valid_data():
    application = InsuranceApplicationCreate(
        **get_valid_application_data()
    )

    assert application.gender == "Male"
    assert application.nominee_name == "Jane Smith"
    assert application.coverage_amount == Decimal("500000")
    assert application.premium_frequency == "annual"


def test_application_requires_coverage_amount_and_valid_frequency():
    data_without_coverage = get_valid_application_data()
    del data_without_coverage["coverage_amount"]
    with pytest.raises(ValidationError):
        InsuranceApplicationCreate(**data_without_coverage)

    data_without_frequency = get_valid_application_data()
    del data_without_frequency["premium_frequency"]
    with pytest.raises(ValidationError):
        InsuranceApplicationCreate(**data_without_frequency)

    data_invalid_frequency = get_valid_application_data()
    data_invalid_frequency["premium_frequency"] = "yearly"
    with pytest.raises(ValidationError):
        InsuranceApplicationCreate(**data_invalid_frequency)


def test_application_with_future_date_of_birth():
    data = get_valid_application_data()
    data["date_of_birth"] = date.today() + timedelta(days=1)

    with pytest.raises(ValidationError):
        InsuranceApplicationCreate(**data)


def test_application_with_future_nominee_dob():
    data = get_valid_application_data()
    data["nominee_dob"] = date.today() + timedelta(days=1)

    with pytest.raises(ValidationError):
        InsuranceApplicationCreate(**data)


def test_application_without_nominee_dob():
    data = get_valid_application_data()
    data["nominee_dob"] = None

    application = InsuranceApplicationCreate(**data)

    assert application.nominee_dob is None


def test_admin_approves_application():
    review = InsuranceApplicationReview(
        status="approved"
    )

    assert review.status == "approved"


def test_admin_rejects_without_reason():
    with pytest.raises(ValidationError):
        InsuranceApplicationReview(
            status="rejected"
        )


def test_admin_rejects_with_reason():
    review = InsuranceApplicationReview(
        status="rejected",
        rejection_reason="Incomplete documentation"
    )

    assert review.status == "rejected"


def test_calculate_age_handles_birthday_boundary():
    today = date.today()
    dob_exact_30 = today - relativedelta(years=30)
    dob_tomorrow_30 = dob_exact_30 + timedelta(days=1)

    assert calculate_age(dob_exact_30) == 30
    assert calculate_age(dob_tomorrow_30) == 29


def _make_mock_db(plan, pricing_rule):
    db = MagicMock()

    def query_side_effect(model):
        query_mock = MagicMock()
        if model is Plan:
            query_mock.filter.return_value.first.return_value = plan
        elif model is PlanPricingRule:
            query_mock.filter.return_value.first.return_value = pricing_rule
        return query_mock

    db.query.side_effect = query_side_effect

    def refresh_side_effect(app):
        if app.id is None:
            app.id = uuid4()
        app.plan = plan

    db.refresh.side_effect = refresh_side_effect
    return db


def test_create_application_uses_matched_pricing_rule():
    plan_id = uuid4()
    rule_id = uuid4()
    customer_id = uuid4()

    plan = Plan(
        id=plan_id,
        name="Care Shield",
        plan_type="individual",
        min_entry_age=18,
        max_entry_age=65,
        duration_months=12,
        is_active=True,
    )
    pricing_rule = SimpleNamespace(
        id=rule_id,
        plan_id=plan_id,
        min_age=25,
        max_age=40,
        coverage_amount=Decimal("1000000"),
        duration_months=24,
        premium_frequency="monthly",
        premium_amount=Decimal("1450"),
        is_active=True,
    )

    db = _make_mock_db(plan, pricing_rule)
    current_user = SimpleNamespace(
        customer=SimpleNamespace(id=customer_id, is_deleted=False)
    )

    payload = get_valid_application_data()
    payload["plan_id"] = plan_id
    payload["premium_frequency"] = "monthly"
    # Even if client sends a different coverage_amount, backend uses the pricing rule's values
    payload["coverage_amount"] = Decimal("999999")
    payload["date_of_birth"] = date.today() - relativedelta(years=30)

    result = create_application(
        data=InsuranceApplicationCreate(**payload),
        db=db,
        current_user=current_user,
    )

    app_data = result["application"]
    assert app_data["pricing_rule_id"] == str(rule_id)
    assert app_data["premium_frequency"] == "monthly"
    assert app_data["premium_amount"] == "1450"
    assert app_data["coverage_amount"] == "1000000"
    assert app_data["duration_months"] == 24
    db.add.assert_called_once()
    db.commit.assert_called_once()


def test_create_application_rejects_age_outside_plan_entry_range():
    plan_id = uuid4()
    plan = Plan(
        id=plan_id,
        name="Care Shield",
        plan_type="individual",
        min_entry_age=18,
        max_entry_age=65,
        duration_months=12,
        is_active=True,
    )
    db = _make_mock_db(plan, None)
    current_user = SimpleNamespace(
        customer=SimpleNamespace(id=uuid4(), is_deleted=False)
    )

    payload = get_valid_application_data()
    payload["plan_id"] = plan_id
    payload["date_of_birth"] = date.today() - relativedelta(years=15)

    with pytest.raises(HTTPException) as exc_info:
        create_application(
            data=InsuranceApplicationCreate(**payload),
            db=db,
            current_user=current_user,
        )

    assert exc_info.value.status_code == 400
    assert "must be between 18 and 65" in exc_info.value.detail


def test_create_application_rejects_when_no_matching_pricing_rule():
    plan_id = uuid4()
    plan = Plan(
        id=plan_id,
        name="Care Shield",
        plan_type="individual",
        min_entry_age=18,
        max_entry_age=65,
        duration_months=12,
        is_active=True,
    )
    db = _make_mock_db(plan, None)
    current_user = SimpleNamespace(
        customer=SimpleNamespace(id=uuid4(), is_deleted=False)
    )

    payload = get_valid_application_data()
    payload["plan_id"] = plan_id
    payload["date_of_birth"] = date.today() - relativedelta(years=30)

    with pytest.raises(HTTPException) as exc_info:
        create_application(
            data=InsuranceApplicationCreate(**payload),
            db=db,
            current_user=current_user,
        )

    assert exc_info.value.status_code == 400
    assert "No active pricing rule" in exc_info.value.detail
