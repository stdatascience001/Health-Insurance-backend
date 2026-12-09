
from datetime import date
from decimal import Decimal
from typing import Literal
from pydantic import BaseModel, Field, model_validator, field_validator
from uuid import UUID

class ChildDependentCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    date_of_birth: date
    gender: str = Field(min_length=1, max_length=20)

    inclusion_category: Literal[
        "initially_included",
        "separately_added",
    ]

    @field_validator("date_of_birth")
    @classmethod
    def validate_child_dob(cls, value):
        if value >= date.today():
            raise ValueError("Child's date of birth must be in the past.")
        return value

#Family member createclass FamilyMemberCreate(BaseModel):
# Family member create schema
class FamilyMemberCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    date_of_birth: date
    gender: str = Field(min_length=1, max_length=20)
    relationship_type: str = Field(min_length=2, max_length=50)

    disease_ids: list[UUID] = Field(default_factory=list)   
    other_disease_description: str | None = Field(default=None, max_length=500)

    @field_validator("date_of_birth")
    @classmethod
    def validate_member_dob(cls, value):
        if value >= date.today():
            raise ValueError("Family member's date of birth must be in the past.")
        return value

class InsuranceApplicationCreate(BaseModel):
    plan_id: UUID
    # coverage_amount: Decimal = Field(gt=0)
    premium_frequency: Literal["monthly", "annual"]

    date_of_birth: date
    gender: str = Field(min_length=1, max_length=20)
    address: str = Field(min_length=5)

    child_dependent: ChildDependentCreate | None = None
    family_members: list[FamilyMemberCreate] = Field(default_factory=list) 

    nominee_name: str = Field(min_length=2, max_length=150)
    nominee_relationship: str = Field(min_length=2, max_length=50)
    nominee_dob: date | None = None
    nominee_phone: str | None = None

    medical_history: str | None = None

    disease_ids: list[UUID] = Field(default_factory=list)
    
    other_disease_description: str | None = Field(default=None, max_length=500,)


    #Customers can submit no unlisted disease.
    # Customers can enter an unlisted disease name.
    # Empty spaces are treated as None.
    # The description cannot exceed 500 characters.
    @field_validator("other_disease_description")
    @classmethod
    def validate_other_disease(cls, value):
        if value is not None:
            value = value.strip()

            if not value:
                return None
        return value

    @field_validator("date_of_birth", "nominee_dob")
    @classmethod
    def validate_dates(cls, value):
        if value is not None and value >= date.today():
            raise ValueError("Date of birth must be in the past.")
        return value

# For the admin so they can approve or reject the application.
class InsuranceApplicationReview(BaseModel):
    status: Literal["approved", "rejected"]
    rejection_reason: str | None = None

    @model_validator(mode="after")
    def validate_rejection_reason(self):
        if self.status == "rejected":
            if not self.rejection_reason or not self.rejection_reason.strip():
                raise ValueError("Rejection reason is required.")
        return self
