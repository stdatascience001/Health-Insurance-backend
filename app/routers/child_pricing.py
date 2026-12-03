
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.service.child_pricing_service import calculate_age, calculate_child_premium


router = APIRouter(
    prefix="/child-pricing",
    tags=["Child Pricing"],
)


class ChildPremiumCalculateRequest(BaseModel):
    date_of_birth: date
    inclusion_category: str
    effective_date: date


class ChildPremiumCalculateResponse(BaseModel):
    age: int
    inclusion_category: str
    annual_premium: Decimal


@router.post("/calculate", response_model=ChildPremiumCalculateResponse)
def calculate_premium(
    request: ChildPremiumCalculateRequest,
    db: Session = Depends(get_db),
):
    try:
        if request.inclusion_category not in (
            "initially_included",
            "separately_added",
        ):
            raise HTTPException(
                status_code=400,
                detail="Invalid child pricing category.",
            )

        if request.date_of_birth > request.effective_date:
            raise HTTPException(
                status_code=400,
                detail="Date of birth cannot be after the policy effective date.",
            )

        age = calculate_age(
            request.date_of_birth,
            request.effective_date,
        )

        premium = calculate_child_premium(
            db=db,
            date_of_birth=request.date_of_birth,
            inclusion_category=request.inclusion_category,
            effective_date=request.effective_date,
        )

        return ChildPremiumCalculateResponse(
            age=age,
            inclusion_category=request.inclusion_category,
            annual_premium=premium,
        )

    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
