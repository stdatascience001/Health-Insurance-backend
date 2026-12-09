
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.database.connection import get_db
from app.core.dependency import get_current_admin_or_super_admin, get_current_user
from app.models.user import User
from app.models.super_admin import SuperAdmin
from app.models.disease import Disease
from app.schemas.disease import DiseaseCreate, DiseaseResponse, DiseaseWaitingPeriodUpdate

from typing import Union

router = APIRouter(prefix="/admin/diseases", tags=["Diseases"])

# Customer-accessible endpoint for active diseases
@router.get("/active", response_model=list[DiseaseResponse])
def get_active_diseases(
    db: Session = Depends(get_db),
    current_user: Union[User, SuperAdmin] = Depends(get_current_user),
):
    """Get all active diseases for customer application form."""
    return (
        db.query(Disease)
        .filter(Disease.is_active == True)
        .order_by(Disease.name.asc())
        .all()
    )


# Create a new disease
@router.post("/", response_model=DiseaseResponse, status_code=status.HTTP_201_CREATED)
def create_disease(
    data: DiseaseCreate,
    db: Session = Depends(get_db),
    admin: Union[User, SuperAdmin] = Depends(get_current_admin_or_super_admin),
):
    disease_name = data.name.strip()

    existing_disease = (
        db.query(Disease)
        .filter(func.lower(Disease.name) == disease_name.lower())
        .first()
    )

    if existing_disease:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Disease already exists.",
        )

    new_disease = Disease(name=disease_name, waiting_period_months=data.waiting_period_months)

    try:
        db.add(new_disease)
        db.commit()
        db.refresh(new_disease)

        return new_disease

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create disease.",
        )


# Get all diseases
@router.get("/", response_model=list[DiseaseResponse])
def get_all_diseases(
    db: Session = Depends(get_db),
    admin: Union[User, SuperAdmin] = Depends(get_current_admin_or_super_admin),
):
    return db.query(Disease).order_by(Disease.name.asc()).all()


# Get disease by ID
@router.get("/{disease_id}", response_model=DiseaseResponse)
def get_disease_by_id(
    disease_id: UUID,
    db: Session = Depends(get_db),
    admin: Union[User, SuperAdmin] = Depends(get_current_admin_or_super_admin),
):
    disease = db.query(Disease).filter(Disease.id == disease_id).first()

    if not disease:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Disease not found.",
        )

    return disease


# Update disease waiting period
@router.patch("/{disease_id}/waiting-period", response_model=DiseaseResponse)
def update_disease_waiting_period(
    disease_id: UUID,
    data: DiseaseWaitingPeriodUpdate,
    db: Session = Depends(get_db),
    admin: Union[User, SuperAdmin] = Depends(get_current_admin_or_super_admin),
):
    disease = db.query(Disease).filter(Disease.id == disease_id).first()

    if not disease:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Disease not found.",
        )

    disease.waiting_period_months = data.waiting_period_months

    try:
        db.commit()
        db.refresh(disease)
        return disease

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update disease waiting period.",
        )

# Activate or deactivate a disease
@router.patch("/{disease_id}/status", response_model=DiseaseResponse)
def update_disease_status(
    disease_id: UUID,
    is_active: bool,
    db: Session = Depends(get_db),
    admin: Union[User, SuperAdmin] = Depends(get_current_admin_or_super_admin),
):
    disease = db.query(Disease).filter(Disease.id == disease_id).first()

    if not disease:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Disease not found.",
        )

    disease.is_active = is_active

    try:
        db.commit()
        db.refresh(disease)
        return disease

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update disease status.",
        )
