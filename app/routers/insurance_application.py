import uuid
import stripe
from uuid import UUID
from datetime import date
from dateutil.relativedelta import relativedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session, joinedload

from app.database.connection import get_db
from app.models.user import User
from app.models.plan import Plan
from app.models.plan_pricing_rule import PlanPricingRule
from app.models.customer import Customer
from app.models.insurance_application import InsuranceApplication
from app.models.disease import Disease
from app.models.policy_disease import PolicyDisease
from app.models.policy import Policy

from app.service.child_pricing_service import (
    calculate_child_premium,
    was_child_previously_covered,
)

from app.schemas.insurance_application import (
    InsuranceApplicationCreate,
    InsuranceApplicationReview,
)

from app.service.policy_diseases import (
    calculate_disease_premium,
    calculate_policy_premium,
)

from app.core.dependency import get_current_user, get_current_admin_or_super_admin
from app.models.application_dependent import ApplicationDependent
from app.models.application_family_member import ApplicationFamilyMember
from app.models.payment import Payment
from app.service.payment_service import create_checkout_session, create_paypal_checkout_order

router = APIRouter(prefix="/applications", tags=["Insurance Applications"])


def calculate_age(date_of_birth: date) -> int:
    today = date.today()
    return relativedelta(today, date_of_birth).years


# The format_application() function is used to convert an Insurance Application database object into a Python dictionary that can be returned as an API response (JSON).
def format_application(application):
    # For approved applications, use policy values. For pending, use application values.
    if application.policy:
        # Approved application - use policy data for base/disease/total, but child_premium from application
        primary_premium = application.policy.base_premium
        child_premium = (
            application.child_premium
        )  # Child premium is stored in application
        disease_premium = application.policy.disease_premium
        premium_amount = application.policy.premium_amount
    else:
        # Pending application - calculate disease premium for display
        disease_count = len(application.diseases)

        # Calculate total disease premium
        disease_premium = calculate_disease_premium(
            application.primary_premium,
            disease_count,
        )
        primary_premium = application.primary_premium
        child_premium = application.child_premium
        premium_amount = application.premium_amount

    return {
        "id": str(application.id),
        "customer_id": str(application.customer_id),
        "plan_id": str(application.plan_id),
        "plan_name": application.plan.name,
        "pricing_rule_id": (
            str(application.pricing_rule_id) if application.pricing_rule_id else None
        ),
        "duration_months": application.duration_months,
        "premium_frequency": application.premium_frequency,
        "primary_premium": str(primary_premium),
        "child_premium": str(child_premium),
        "disease_premium": str(disease_premium),
        "premium_amount": str(premium_amount),
        "coverage_amount": str(application.coverage_amount),
        "date_of_birth": application.date_of_birth.isoformat(),
        "gender": application.gender,
        "address": application.address,
        "nominee_name": application.nominee_name,
        "nominee_relationship": application.nominee_relationship,
        "nominee_dob": (
            application.nominee_dob.isoformat() if application.nominee_dob else None
        ),
        "nominee_phone": application.nominee_phone,
        "medical_history": application.medical_history,
        "status": application.status,
        "rejection_reason": application.rejection_reason,
        "created_at": (
            application.created_at.isoformat() if application.created_at else None
        ),
        "child_dependent": (
            {
                "full_name": application.dependent.full_name,
                "date_of_birth": application.dependent.date_of_birth.isoformat(),
                "gender": application.dependent.gender,
                "inclusion_category": application.dependent.inclusion_category,
            }
            if application.dependent
            else None
        ),
        "family_members": [
            {
                "id": str(member.id),
                "full_name": member.full_name,
                "date_of_birth": member.date_of_birth.isoformat(),
                "gender": member.gender,
                "relationship_type": member.relationship_type,
                "diseases": [
                    {
                        "id": str(disease.disease_id) if disease.disease_id else None,
                        "name": disease.disease_name,
                        "is_other_disease": disease.is_other_disease,
                        "other_disease_description": disease.other_disease_description,
                        "waiting_period_months": disease.waiting_period_months,
                    }
                    for disease in member.policy_diseases
                ],
            }
            for member in application.family_members
        ],
        "diseases": [
            {
                "id": str(item.disease_id) if item.disease_id else None,
                "name": item.disease_name,
                "is_other_disease": item.is_other_disease,
                "other_disease_description": item.other_disease_description,
                "waiting_period_months": item.waiting_period_months,
            }
            for item in (
                application.policy.diseases
                if application.policy
                else application.diseases
            )
        ],
    }


# 1. Submit Insurance Application
@router.post("/", status_code=status.HTTP_201_CREATED)
def create_application(
    data: InsuranceApplicationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # Get logged-in customer's profile
    customer = current_user.customer

    if not customer or customer.is_deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Customer profile not found.",
        )

    # Check whether selected plan exists and is active
    plan = (
        db.query(Plan)
        .filter(
            Plan.id == data.plan_id,
            Plan.is_active == True,
        )
        .first()
    )

    if not plan:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Insurance plan not found or inactive.",
        )

    # Identify whether this is a Family or Individual plan
    is_family_plan = plan.plan_type.strip().lower() == "family"

    # If this is a Family Insurance plan and the applicant has also provided a child through the old Individual Insurance child-dependent field, reject the request.
    if is_family_plan and data.child_dependent:
        raise HTTPException(
            status_code=400,
            detail="Use family members when applying for a Family Insurance plan.",
        )

    # This will prevent adding multiple family members to the individual plan.
    if not is_family_plan and data.family_members:
        raise HTTPException(
            status_code=400,
            detail="Family members can only be added to a Family Insurance plan.",
        )
    # The Family Plan should include at least one family member.
    if is_family_plan and not data.family_members:
        raise HTTPException(
            status_code=400, detail="At least one additional family member is required."
        )
    # minimum and maximum number of family members configured for the selected Family Insurance plan.
    if is_family_plan:
        family_config = plan.family_config

        if not family_config or not family_config.is_active:
            raise HTTPException(
                status_code=400,
                detail="Family configuration is not available for this plan.",
            )
        member_count = len(data.family_members)

        if member_count < family_config.min_members:
            raise HTTPException(
                status_code=400,
                detail=f"At least {family_config.min_members} family members are required.",
            )
        if member_count > family_config.max_members:
            raise HTTPException(
                status_code=400,
                detail=f"Maximum {family_config.max_members} family are allowed.",
            )
    # customers can only add family members whose relationships are permitted by the admin for the selected insurance plan.
    if is_family_plan:
        eligible_relationships = {
            item.relationship_type.strip().lower(): item
            for item in plan.eligible_relationships
            if item.is_active
        }
        for member in data.family_members:
            relationship_type = member.relationship_type.strip().lower()

            eligible_relationship = eligible_relationships.get(relationship_type)

            if not eligible_relationship:
                raise HTTPException(
                    status_code=400,
                    detail=f"Relationship '{member.relationship_type}' is not allowed in this insurance plan.",  # checks that is this relationship is allowed in this insurance plan.
                )
            # Calculate the member current age
            member_age = calculate_age(member.date_of_birth)

            if (
                eligible_relationship.min_age is None
                or eligible_relationship.max_age is None
            ):
                raise HTTPException(
                    status_code=400,
                    detail=f"Age limits are not configured for '{member.relationship_type}'.",
                )
            if not (
                eligible_relationship.min_age
                <= member_age
                <= eligible_relationship.max_age
            ):
                raise HTTPException(
                    status_code=400,
                    detail=(
                        f"{member.relationship_type} age ({member_age}) must be between "
                        f"{eligible_relationship.min_age} and "
                        f"{eligible_relationship.max_age} years."
                    ),
                )

    # Calculate customer's age
    customer_age = calculate_age(data.date_of_birth)

    if customer_age < plan.min_entry_age or customer_age > plan.max_entry_age:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Applicant age ({customer_age}) must be between "
                f"{plan.min_entry_age} and {plan.max_entry_age} for this plan."
            ),
        )

    # Find matching active pricing rule
    pricing_rule = (
        db.query(PlanPricingRule)
        .filter(
            PlanPricingRule.plan_id == plan.id,
            PlanPricingRule.is_active == True,
            PlanPricingRule.min_age <= customer_age,
            PlanPricingRule.max_age >= customer_age,
            PlanPricingRule.premium_frequency == data.premium_frequency,
        )
        .first()
    )

    if not pricing_rule:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "No active pricing rule is available for this customer's age "
                "and selected payment frequency."
            ),
        )

    # Validate child details if a dependent is included
    # Calculate child premium if a dependent is included

    child_premium = Decimal("0.00")

    if data.child_dependent:

        child_age = calculate_age(data.child_dependent.date_of_birth)

        if data.child_dependent.date_of_birth <= data.date_of_birth:
            raise HTTPException(
                status_code=400,
                detail="Child's date of birth must be later than the primary applicant's date of birth.",
            )

        inclusion_category = data.child_dependent.inclusion_category

        if child_age < 6:
            if inclusion_category != "initially_included":
                raise HTTPException(
                    status_code=400,
                    detail="Children below 6 years must be initially included.",
                )

        elif inclusion_category == "initially_included":
            previously_covered = was_child_previously_covered(
                db=db,
                customer_id=customer.id,
                full_name=data.child_dependent.full_name,
                date_of_birth=data.child_dependent.date_of_birth,
            )

            if not previously_covered:
                raise HTTPException(
                    status_code=400,
                    detail="Only previously covered children can use the initially included transition pricing.",
                )

        elif inclusion_category == "separately_added":
            if not 6 <= child_age <= 10:
                raise HTTPException(
                    status_code=400,
                    detail="Separately added children must be between 6 and 10 years old.",
                )
        else:
            raise HTTPException(
                status_code=400,
                detail="Invalid child inclusion category.",
            )

        try:
            child_premium = calculate_child_premium(
                db=db,
                date_of_birth=data.child_dependent.date_of_birth,
                inclusion_category=inclusion_category,
                effective_date=date.today(),
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

        # Child pricing is currently annual only.
        if child_premium > 0 and data.premium_frequency != "annual":
            raise HTTPException(
                status_code=400,
                detail="Applications with an additional child premium currently require annual payment.",
            )

    # Fetch selected diseases first to calculate disease premium
    selected_diseases = []
    if data.disease_ids:
        if len(data.disease_ids) != len(set(data.disease_ids)):
            raise HTTPException(
                status_code=400,
                detail="Duplicate diseases are not allowed.",
            )
        selected_diseases = (
            db.query(Disease)
            .filter(
                Disease.id.in_(data.disease_ids),
                Disease.is_active == True,
            )
            .all()
        )
        if len(selected_diseases) != len(data.disease_ids):
            raise HTTPException(
                status_code=400,
                detail="One or more selected diseases are invalid or inactive.",
            )

    # Create application using the matched pricing rule
    # Calculate disease premium for configured diseases
    disease_count = len(selected_diseases)
    # Include the primary applicant's other disease
    if data.other_disease_description:
        disease_count += 1

    # Count disease decleared by all family members
    for member in data.family_members:
        disease_count += len(member.disease_ids)
        if member.other_disease_description:
            disease_count += 1
    # Calculate total disease premium

    disease_premium = calculate_disease_premium(
        Decimal(str(pricing_rule.premium_amount)),
        disease_count,
    )

    application = InsuranceApplication(
        customer_id=customer.id,
        plan_id=plan.id,
        pricing_rule_id=pricing_rule.id,
        duration_months=pricing_rule.duration_months,
        premium_frequency=pricing_rule.premium_frequency,
        primary_premium=Decimal(str(pricing_rule.premium_amount)),
        child_premium=child_premium,
        date_of_birth=data.date_of_birth,
        gender=data.gender,
        address=data.address,
        nominee_name=data.nominee_name,
        nominee_relationship=data.nominee_relationship,
        nominee_dob=data.nominee_dob,
        nominee_phone=data.nominee_phone,
        medical_history=data.medical_history,
        premium_amount=(
            Decimal(str(pricing_rule.premium_amount)) + child_premium + disease_premium
        ),
        coverage_amount=pricing_rule.coverage_amount,
        status="pending",
    )

    # Attach family member and their disease decleration
    if is_family_plan:
        for member_data in data.family_members:

            family_member = ApplicationFamilyMember(
                full_name=member_data.full_name,
                date_of_birth=member_data.date_of_birth,
                gender=member_data.gender,
                relationship_type=member_data.relationship_type,
            )

            # create an empty list to store the diseases selected by the current family member.
            member_diseases = []

            # checks whether the current family member has selected any diseases.
            if member_data.disease_ids:
                if len(member_data.disease_ids) != len(set(member_data.disease_ids)):
                    raise HTTPException(
                        status_code=400,
                        detail=f"Duplicate diseases are not allowed for {member_data.full_name}.",
                    )

                member_diseases = (
                    db.query(Disease)
                    .filter(
                        Disease.id.in_(
                            member_data.disease_ids
                        ),  # The disease ID must match one of the IDs received from the frontend.
                        Disease.is_active == True,  # The disease must be active
                    )
                    .all()
                )
                if len(member_diseases) != len(member_data.disease_ids):
                    raise HTTPException(
                        status_code=400,
                        detail=f"One or more selected diseases are invalid or inactive for {member_data.full_name}.",
                    )
            # Attach diseases to this family member
            for disease in member_diseases:
                family_member.policy_diseases.append(
                    PolicyDisease(
                        application_id=application.id,
                        disease_id=disease.id,
                        disease_name=disease.name,
                        premium_increase_percentage=Decimal("2.00"),
                        waiting_period_months=disease.waiting_period_months,
                    )
                )
            # Attach other disease description if provided
            if member_data.other_disease_description:
                family_member.policy_diseases.append(
                    PolicyDisease(
                        application_id=application.id,
                        disease_name="Other",
                        disease_id=None,
                        other_disease_description=member_data.other_disease_description,
                        is_other_disease=True,
                        premium_increase_percentage=Decimal("2.00"),
                    )
                )

            application.family_members.append(family_member)

    # Attach child dependent if provided
    if data.child_dependent:
        dependent = ApplicationDependent(
            full_name=data.child_dependent.full_name,
            date_of_birth=data.child_dependent.date_of_birth,
            gender=data.child_dependent.gender,
            inclusion_category=data.child_dependent.inclusion_category,
        )

        application.dependent = dependent

    # Attach selected diseases to the application
    for disease in selected_diseases:
        application.diseases.append(
            PolicyDisease(
                disease_id=disease.id,
                disease_name=disease.name,
                premium_increase_percentage=Decimal("2.00"),
                waiting_period_months=disease.waiting_period_months,
            )
        )
    if data.other_disease_description:
        application.diseases.append(
            PolicyDisease(
                disease_name="Other",
                disease_id=None,
                other_disease_description=data.other_disease_description,
                is_other_disease=True,
                premium_increase_percentage=Decimal("2.00"),
            )
        )
    try:
        db.add(application)
        # Generate application ID before assigning it to family diseases
        db.flush()
        # Assign application_id to all family member disease records
        for member in application.family_members:
            for disease in member.policy_diseases:
                disease.application_id = application.id

        db.commit()
        db.refresh(application)

        return {
            "message": "Insurance application submitted successfully.",
            "application": format_application(application),
        }

    except Exception:
        db.rollback()
        raise


# 2. Customer views their own applications
@router.get("/my")
def get_my_applications(
    db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    customer = current_user.customer

    if not customer or customer.is_deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Customer profile not found."
        )

    applications = (
        db.query(InsuranceApplication)
        .options(
            joinedload(InsuranceApplication.diseases),
            joinedload(InsuranceApplication.policy),
        )
        .filter(InsuranceApplication.customer_id == customer.id)
        .order_by(InsuranceApplication.created_at.desc())
        .all()
    )

    return [format_application(application) for application in applications]


# 3. Admin views all applications (DONE)
@router.get("/")
def get_all_applications(
    page: int = Query(1, ge=1),
    limit: int = Query(10, ge=1, le=50),
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_or_super_admin),
):
    query = db.query(InsuranceApplication)

    # Get total number of applications
    total = query.count()

    # calculate how records to skip
    offset = (page - 1) * limit

    # Fetch only the records required for the current page
    applications = (
        query.options(
            joinedload(InsuranceApplication.diseases),
            joinedload(InsuranceApplication.policy),
        )
        .order_by(
            InsuranceApplication.created_at.desc(),
            InsuranceApplication.id.desc(),
        )
        .offset(offset)
        .limit(limit)
        .all()
    )

    items = [
        {
            **format_application(application),
            "customer_name": application.customer.full_name,
            "customer_email": application.customer.email,
        }
        for application in applications
    ]

    return {
        "items": items,
        "total": total,
        "page": page,
        "limit": limit,
        "total_pages": (total + limit - 1) // limit,
    }


# 4. View a single application
@router.get("/{application_id}")
def get_application(
    application_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    application = (
        db.query(InsuranceApplication)
        .options(
            joinedload(InsuranceApplication.diseases),
            joinedload(InsuranceApplication.policy),
        )
        .filter(InsuranceApplication.id == application_id)
        .first()
    )

    if not application:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Application not found."
        )

    # Customers can only view their own applications
    if current_user.role == "customer":
        customer = current_user.customer

        if (
            not customer
            or customer.is_deleted
            or application.customer_id != customer.id
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You cannot access this application.",
            )

    elif current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Access denied."
        )

    return format_application(application)


# for the admin approval and rejection of application....

# Admin approval and rejection of insurance applications
@router.patch("/{application_id}/review")
def review_application(
    application_id: UUID,
    data: InsuranceApplicationReview,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_or_super_admin),
):
    application = (
        db.query(InsuranceApplication)
        .options(
            joinedload(InsuranceApplication.diseases),
        )
        .filter(InsuranceApplication.id == application_id)
        .first()
    )

    if not application:
        raise HTTPException(
            status_code=404,
            detail="Application not found.",
        )

    if application.status != "pending":
        raise HTTPException(
            status_code=400,
            detail="Only pending applications can be reviewed.",
        )

    if data.status == "rejected":
        application.status = "rejected"
        application.rejection_reason = (
            data.rejection_reason.strip()
            if data.rejection_reason
            else None
        )

    else:
        if not application.duration_months:
            raise HTTPException(
                status_code=400,
                detail="Application duration is missing.",
            )

        # Calculate disease premium using the original base premium.
        declared_diseases = list(application.diseases)
        disease_count = len(declared_diseases)

        disease_premium = calculate_disease_premium(
            application.primary_premium,
            disease_count,
        )

        # Calculate final payable premium.
        base_premium = Decimal(str(application.primary_premium or 0))
        child_premium = Decimal(str(application.child_premium or 0))

        application.disease_premium = disease_premium

        application.premium_amount = (
            base_premium + child_premium + disease_premium
        ).quantize(Decimal("0.01"))

        application.status = "approved"
        application.rejection_reason = None

        # IMPORTANT:
        # Do not create a Policy here.
        # Do not transfer disease records here.
        # Policy creation will happen after verified Stripe payment.

    db.commit()
    db.refresh(application)

    return {
        "message": f"Application {data.status} successfully.",
        "application": format_application(application),
    }


@router.post("/{application_id}/pay")
def pay_application(
    application_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        # 1. Get the logged-in customer's profile
        customer = (
            db.query(Customer)
            .filter(Customer.user_id == current_user.id)
            .first()
        )

        if not customer:
            raise HTTPException(
                status_code=404,
                detail="Customer profile not found.",
            )

        # 2. Fetch the application belonging to this customer
        application = (
            db.query(InsuranceApplication)
            .filter(
                InsuranceApplication.id == application_id,
                InsuranceApplication.customer_id == customer.id,
            )
            .first()
        )

        if not application:
            raise HTTPException(
                status_code=404,
                detail="Application not found.",
            )

        # 3. Check application approval
        if application.status != "approved":
            raise HTTPException(
                status_code=400,
                detail="Payment is available only for approved applications.",
            )

        # 4. Create Stripe Checkout Session
        checkout_url = create_checkout_session(
            db=db,
            application=application,
            customer_id=customer.id,
        )

        # 5. Return Checkout URL
        return {
            "message": "Checkout session created successfully.",
            "checkout_url": checkout_url,
        }

    except HTTPException:
        raise

    except stripe.StripeError as e:
        db.rollback()
        raise HTTPException(
            status_code=502,
            detail=f"Stripe payment error: {str(e)}",
        )

    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to initiate payment.",
        )

#For the paypal intergation 
@router.post("/{application_id}/pay/paypal")
async def pay_application_with_paypal(
    application_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        # 1. Get the logged-in customer's profile
        customer = (
            db.query(Customer)
            .filter(Customer.user_id == current_user.id)
            .first()
        )

        if not customer:
            raise HTTPException(
                status_code=404,
                detail="Customer profile not found.",
            )

        # 2. Fetch the application belonging to this customer
        application = (
            db.query(InsuranceApplication)
            .filter(
                InsuranceApplication.id == application_id,
                InsuranceApplication.customer_id == customer.id,
            )
            .first()
        )

        if not application:
            raise HTTPException(
                status_code=404,
                detail="Application not found.",
            )

        # 3. Check application approval
        if application.status != "approved":
            raise HTTPException(
                status_code=400,
                detail="Payment is available only for approved applications.",
            )

        # 4. Create PayPal checkout order
        approval_url = await create_paypal_checkout_order(
            db=db,
            application=application,
            customer_id=customer.id,
        )

        # 5. Return PayPal approval URL
        return {
            "message": "PayPal order created successfully.",
            "checkout_url": approval_url,
        }

    except HTTPException:
        raise

    except Exception as e:
        db.rollback()
        print("PayPal order creation error:", repr(e))
        raise HTTPException(
            status_code=502,
            detail="Unable to initiate PayPal payment.",
        )
