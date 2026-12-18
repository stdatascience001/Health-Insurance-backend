from typing import Union
from sqlalchemy.orm import Session
from sqlalchemy import func
from fastapi import APIRouter, Depends, HTTPException, status
from uuid import UUID

from sqlalchemy import desc
from app.models.login_activity import LoginActivity
from app.schemas.login_activity import LoginActivityResponse
from app.service.device_info_service import get_device_info


from app.database.connection import get_db
from app.core.dependency import get_current_admin_or_super_admin
from app.models.user import User
from app.models.super_admin import SuperAdmin
from app.models.customer import Customer
from app.models.insurance_application import InsuranceApplication
from app.models.policy import Policy
from app.schemas.customer import CustomerUpdate

from app.models.plan import Plan
from app.models.plan_pricing_rule import PlanPricingRule
from app.models.plan_benefit import PlanBenefit
from app.models.plan_condition import PlanCondition

from app.schemas.plan import PlanCreate

router = APIRouter(prefix="/admin", tags=["Admin"])


@router.get("/dashboard")
def get_admin_dashboard(
    db: Session = Depends(get_db),
    admin: Union[User, SuperAdmin] = Depends(get_current_admin_or_super_admin),
):
    total_users = db.query(func.count(User.id)).scalar() or 0

    total_customers = db.query(func.count(Customer.id)).scalar() or 0

    total_admins = (
        db.query(func.count(User.id)).filter(User.role == "admin").scalar() or 0
    )

    total_applications = db.query(func.count(InsuranceApplication.id)).scalar() or 0
    total_policies = db.query(func.count(Policy.id)).scalar() or 0

    return {
        "message": "Admin dashboard statistics",
        "total_users": total_users,
        "total_customers": total_customers,
        "total_admins": total_admins,
        "total_applications": total_applications,
        "total_policies": total_policies,
    }


# Only fetch the customer whose value is deleted is False
@router.get("/customers")
def get_all_customers(
    db: Session = Depends(get_db),
    admin: Union[User, SuperAdmin] = Depends(get_current_admin_or_super_admin),
):
    customers = db.query(Customer).filter(Customer.is_deleted == False).all()

    result = []
    for customer in customers:
        customer_dict = {
            "id": customer.id,
            "user_id": customer.user_id,
            "full_name": customer.full_name,
            "email": customer.email,
            "phone": customer.phone,
            "is_deleted": customer.is_deleted,
            "is_banned": customer.user.is_banned if customer.user else False,
            "created_at": customer.created_at,
        }
        result.append(customer_dict)

    return result

#Get the statstics of the customer
@router.get("/{customer_id}/overview")
def get_customer_overview(
    customer_id: UUID,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_or_super_admin)
):
    #First check whether the customer exists
    customer = (
        db.query(Customer)
        .filter(Customer.id == customer_id, Customer.is_deleted == False)
        .first()
    )
    if not customer:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Customer not found."
        )
    # Total applications submitted
    total_applications = db.query(
        func.count(InsuranceApplication.id)
    ).filter(
        InsuranceApplication.customer_id == customer_id
    ).scalar()

    # Total policies issued
    total_policies = db.query(
        func.count(Policy.id)
    ).filter(
        Policy.customer_id == customer_id
    ).scalar()

    # Total distinct plans purchased
    total_plans_purchased = db.query(
        func.count(func.distinct(Policy.plan_id))
    ).filter(
        Policy.customer_id == customer_id
    ).scalar()

    # Total active policies
    active_policies = db.query(
        func.count(Policy.id)
    ).filter(
        Policy.customer_id == customer_id,
        Policy.status == "active"
    ).scalar()

    return {
        "customer_id": str(customer.id),
        "total_applications": total_applications,
        "total_policies": total_policies,
        "total_plans_purchased": total_plans_purchased,
        "active_policies": active_policies
    }

# Delete the customers
@router.delete("/customers/{customer_id}")
def delete_customer(
    customer_id: UUID,
    db: Session = Depends(get_db),
    admin: Union[User, SuperAdmin] = Depends(get_current_admin_or_super_admin),
):
    customer = (
        db.query(Customer)
        .filter(Customer.id == customer_id, Customer.is_deleted == False)
        .first()
    )

    if not customer:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found."
        )

    user = db.query(User).filter(User.id == customer.user_id).first()

    customer.is_deleted = True

    if user:
        user.is_deleted = True

    db.commit()

    return {"message": "Customer deleted successfully."}


# Individual customer details view
@router.get("/customers/{customer_id}")
def get_customer_by_id(
    customer_id: UUID,
    db: Session = Depends(get_db),
    admin: Union[User, SuperAdmin] = Depends(get_current_admin_or_super_admin),
):
    customer = (
        db.query(Customer)
        .filter(Customer.id == customer_id, Customer.is_deleted == False)
        .first()
    )

    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found.")

    return {
        "id": customer.id,
        "user_id": customer.user_id,
        "full_name": customer.full_name,
        "email": customer.email,
        "phone": customer.phone,
        "is_deleted": customer.is_deleted,
        "is_banned": customer.user.is_banned if customer.user else False,
        "created_at": customer.created_at,
    }


# For Update the customer API
@router.patch("/customers/{customer_id}")
def update_customer(
    customer_id: UUID,
    data: CustomerUpdate,
    db: Session = Depends(get_db),
    admin: Union[User, SuperAdmin] = Depends(get_current_admin_or_super_admin),
):
    customer = (
        db.query(Customer)
        .filter(
            Customer.id == customer_id,
            Customer.is_deleted == False,
        )
        .first()
    )

    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found.")

    update_data = data.model_dump(exclude_unset=True)

    if "email" in update_data:
        new_email = str(update_data.pop("email")).strip().lower()

        existing_customer = (
            db.query(Customer)
            .filter(
                Customer.email == new_email,
                Customer.id != customer_id,
                Customer.is_deleted == False,
            )
            .first()
        )

        if existing_customer:
            raise HTTPException(status_code=409, detail="Email is already registered.")

        customer.email = new_email

    for field, value in update_data.items():
        setattr(customer, field, value)

    try:
        db.commit()
        db.refresh(customer)
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail="Failed to update customer.")

    return {
        "message": "Customer updated successfully.",
        "customer": {
            "id": customer.id,
            "user_id": customer.user_id,
            "full_name": customer.full_name,
            "email": customer.email,
            "phone": customer.phone,
            "is_deleted": customer.is_deleted,
            "is_banned": customer.user.is_banned if customer.user else False,
            "created_at": customer.created_at,
        },
    }


# Create a new insurance plan
@router.post("/plans", status_code=status.HTTP_201_CREATED)
def create_plan(
    data: PlanCreate,
    db: Session = Depends(get_db),
    admin: Union[User, SuperAdmin] = Depends(get_current_admin_or_super_admin),
):
    try:
        # Create the main plan
        new_plan = Plan(
            name=data.name,
            description=data.description,
            plan_type=data.plan_type,
            min_entry_age=data.min_entry_age,
            max_entry_age=data.max_entry_age,
            duration_months=data.duration_months,
            is_active=True,
        )

        db.add(new_plan)
        db.flush()

        # Create pricing rules
        for rule in data.pricing_rules:
            pricing_rule = PlanPricingRule(
                plan_id=new_plan.id,
                min_age=rule.min_age,
                max_age=rule.max_age,
                coverage_amount=rule.coverage_amount,
                duration_months=rule.duration_months,
                premium_frequency=rule.premium_frequency,
                premium_amount=rule.premium_amount,
                is_active=rule.is_active,
            )

            db.add(pricing_rule)

        # Create plan benefits
        for benefit in data.benefits:
            plan_benefit = PlanBenefit(
                plan_id=new_plan.id,
                benefit_name=benefit.benefit_name,
                description=benefit.description,
                is_included=benefit.is_included,
            )

            db.add(plan_benefit)

        # Create plan conditions
        for condition in data.conditions:
            plan_condition = PlanCondition(
                plan_id=new_plan.id,
                condition_type=condition.condition_type,
                condition_value=condition.condition_value,
                description=condition.description,
            )

            db.add(plan_condition)

        db.commit()
        db.refresh(new_plan)

        return {
            "message": "Insurance plan created successfully.",
            "plan": {
                "id": str(new_plan.id),
                "name": new_plan.name,
                "description": new_plan.description,
                "plan_type": new_plan.plan_type,
                "min_entry_age": new_plan.min_entry_age,
                "max_entry_age": new_plan.max_entry_age,
                "duration_months": new_plan.duration_months,
                "is_active": new_plan.is_active,
            },
        }

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create insurance plan.",
        )

# Login activities
@router.get("/login-activities", response_model=list[LoginActivityResponse])
def get_login_activities(
    db: Session = Depends(get_db),
    current_super_admin: SuperAdmin = Depends(get_current_admin_or_super_admin),
):
    activities = (
        db.query(LoginActivity)
        .order_by(desc(LoginActivity.created_at))
        .all()
    )

    results = []

    for activity in activities:
        device_info = get_device_info(activity.user_agent)
        
        # Get user ban status if user_id exists
        is_banned = False
        if activity.user_id:
            user = db.query(User).filter(User.id == activity.user_id).first()
            if user:
                is_banned = user.is_banned

        activity_data = {
            "id": activity.id,
            "user_id": activity.user_id,
            "super_admin_id": activity.super_admin_id,
            "email": activity.email,
            "auth_method": activity.auth_method,
            "status": activity.status,
            "failure_reason": activity.failure_reason,
            "ip_address": activity.ip_address,
            "user_agent": activity.user_agent,
            "browser": device_info["browser"],
            "browser_version": device_info["browser_version"],
            "os": device_info["os"],
            "device": device_info["device"],
            "is_suspicious": activity.is_suspicious,
            "suspicious_reason": activity.suspicious_reason,
            "is_banned": is_banned,
            "created_at": activity.created_at,
        }
        results.append(LoginActivityResponse(**activity_data))

    return results