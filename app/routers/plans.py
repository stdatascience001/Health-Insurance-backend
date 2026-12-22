from fastapi import APIRouter, Depends, HTTPException, status, Body, Request
from sqlalchemy.orm import Session, joinedload
from uuid import UUID

from app.database.connection import get_db
from app.models.user import User
from app.models.plan import Plan
from app.schemas.plan import PlanCreate
from app.models.plan_benefit import PlanBenefit
from app.models.plan_condition import PlanCondition
from app.models.plan_pricing_rule import PlanPricingRule
from app.models.plan_family_config import PlanFamilyConfig
from app.models.plan_eligible_relationship import PlanEligibleRelationship
from app.models.plan_illness_coverage import PlanIllnessCoverage
from app.core.dependency import get_current_admin_or_super_admin


router = APIRouter(prefix="/admin/plans", tags=["Plans"])


#Admin route for creating the plans...(DONE)
@router.post("/", status_code=status.HTTP_201_CREATED)
def create_plan(
    data: PlanCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_or_super_admin),
):
    existing_plan = db.query(Plan).filter(Plan.name == data.name).first()

    if existing_plan:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Plan already exists."
        )

    try:
        # 1. Create main plan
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

        # Create family configuration
        if data.family_config:
            family_config = PlanFamilyConfig(
                plan_id=new_plan.id,
                min_members=data.family_config.min_members,
                max_members=data.family_config.max_members,
                coverage_type=data.family_config.coverage_type,
                is_active=data.family_config.is_active,
            )
            db.add(family_config)

        # Create eligible relationships
        for relationship_data in data.eligible_relationships:
            eligible_relationship = PlanEligibleRelationship(
                plan_id=new_plan.id,
                relationship_type=relationship_data.relationship_type,
                is_active=relationship_data.is_active,
                min_age=relationship_data.min_age,
                max_age=relationship_data.max_age
            )
            db.add(eligible_relationship)

        # Create illness coverages
        for illness_data in data.illness_coverages:
            illness_coverage = PlanIllnessCoverage(
                plan_id=new_plan.id,
                illness_name=illness_data.illness_name,
                category=illness_data.category,
                is_covered=illness_data.is_covered,
                coverage_limit=illness_data.coverage_limit,
                waiting_period_months=illness_data.waiting_period_months,
                notes=illness_data.notes
            )
            db.add(illness_coverage)

        # 2. Create pricing rules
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

        # 3. Create benefits
        for benefit in data.benefits:
            plan_benefit = PlanBenefit(
                plan_id=new_plan.id,
                benefit_name=benefit.benefit_name,
                description=benefit.description,
                is_included=benefit.is_included,
            )
            db.add(plan_benefit)

        # 4. Create conditions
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
            "message": "Health insurance plan created successfully.",
            "plan": {
                "id": str(new_plan.id),
                "name": new_plan.name,
                "description": new_plan.description,
                "plan_type": new_plan.plan_type,
                "min_entry_age": new_plan.min_entry_age,
                "max_entry_age": new_plan.max_entry_age,
                "duration_months": new_plan.duration_months,
                "is_active": new_plan.is_active,

                "family_config": {
                    "min_members": new_plan.family_config.min_members,
                    "max_members": new_plan.family_config.max_members,
                    "coverage_type": new_plan.family_config.coverage_type,
                    "is_active": new_plan.family_config.is_active,
                } if new_plan.family_config else None,

                "eligible_relationships": [
                    {
                        "id": str(item.id),
                        "relationship_type": item.relationship_type,
                        "is_active": item.is_active,
                        "min_age": item.min_age,
                        "max_age": item.max_age
                    }
                    for item in new_plan.eligible_relationships
                ],
            },
        }

    except Exception:
        db.rollback()
        raise


# Admin: Get ALL created plans (DONE)
@router.get("/")
def get_plans(db: Session = Depends(get_db), admin: User = Depends(get_current_admin_or_super_admin)):
    plans = (
        db.query(Plan)
        .options(
            joinedload(Plan.pricing_rules),
            joinedload(Plan.benefits),
            joinedload(Plan.conditions),
            joinedload(Plan.family_config),
            joinedload(Plan.eligible_relationships)
        )
        .all()
    )
    return plans

# Customer: Get available plans
@router.get("/available/plans")
def get_available_plans(request: Request, db: Session = Depends(get_db)):
    # the url can't be directly opened on the broweser
    accept_header = request.headers.get("accept", "").lower()     #this accepts the incoming Accept request headers.
    if "text/html" in accept_header:                              #if request starts with text/html
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid Origin or Referer"
        )
    plans = (
        db.query(Plan)
        .options(
            joinedload(Plan.pricing_rules),
            joinedload(Plan.benefits),
            joinedload(Plan.conditions),
            joinedload(Plan.family_config),
            joinedload(Plan.eligible_relationships),
            joinedload(Plan.illness_coverages)
        )
        .filter(Plan.is_active == True)
        .all()
    )

    return plans


# Admin: Activate or deactivate a plan    (DONE)
@router.patch("/{plan_id}/status")
def update_plan_status(
    plan_id: UUID,
    is_active: bool = Body(..., embed=True),
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_or_super_admin),
):
    plan = (
        db.query(Plan)
        .options(
        joinedload(Plan.pricing_rules),
        joinedload(Plan.benefits),
        joinedload(Plan.conditions),
        joinedload(Plan.family_config),
        joinedload(Plan.eligible_relationships),
        joinedload(Plan.illness_coverages))
        .filter(Plan.id == plan_id)
        .first()
    )
    if not plan:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Plan not found."
        )

    plan.is_active = is_active

    try:
        db.commit()
        db.refresh(plan)
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update plan status.",
        )

    return {
        "message": f"Plan {'activated' if is_active else 'deactivated'} successfully.",
        "plan": plan,
    }

# Admin: Get a specific plan with all its details (DONE)
@router.get("/{plan_id}")
def get_plan_by_id(
    plan_id: UUID,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_or_super_admin)
):
    plan = (
        db.query(Plan)
        .options(
            joinedload(Plan.pricing_rules),
            joinedload(Plan.benefits),
            joinedload(Plan.conditions),
            joinedload(Plan.family_config),
            joinedload(Plan.eligible_relationships),
            joinedload(Plan.illness_coverages)
        )
        .filter(Plan.id == plan_id)
        .first()
    )

    if not plan:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Insurance plan not found."
        )

    return plan

# Admin: Update complete insurance plan
@router.put("/{plan_id}")
def update_plan(
    plan_id: UUID,
    data: PlanCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_or_super_admin)
):
    plan = (
        db.query(Plan)
        .options(
            joinedload(Plan.family_config),
            joinedload(Plan.eligible_relationships),
            joinedload(Plan.pricing_rules),
            joinedload(Plan.benefits),
            joinedload(Plan.conditions),
            joinedload(Plan.illness_coverages),
        )
        .filter(Plan.id == plan_id)
        .first()
    )

    if not plan:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Insurance plan not found."
        )

    existing_name = db.query(Plan).filter(
        Plan.name == data.name,
        Plan.id != plan_id
    ).first()

    if existing_name:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Another plan with this name already exists."
        )

    try:
        # 1. Update main plan information
        plan.name = data.name
        plan.description = data.description
        plan.plan_type = data.plan_type
        plan.min_entry_age = data.min_entry_age
        plan.max_entry_age = data.max_entry_age
        plan.duration_months = data.duration_months
        # 2. Update family configuration
        if data.family_config:
            if plan.family_config:
                plan.family_config.min_members = data.family_config.min_members
                plan.family_config.max_members = data.family_config.max_members
                plan.family_config.coverage_type = data.family_config.coverage_type
                plan.family_config.is_active = data.family_config.is_active
            else:
                plan.family_config = PlanFamilyConfig(
                    min_members=data.family_config.min_members,
                    max_members=data.family_config.max_members,
                    coverage_type=data.family_config.coverage_type,
                    is_active=data.family_config.is_active,
                )
        else:
            plan.family_config = None

        # 3. Update eligible relationships
        existing_relationships = {
            item.id: item for item in plan.eligible_relationships
        }

        updated_relationships = []
        seen_relationship_ids = set()

        for item in data.eligible_relationships:
            if item.id:
                relationship = existing_relationships.get(item.id)

                if not relationship or item.id in seen_relationship_ids:
                    raise HTTPException(
                        status_code=400,
                        detail="Invalid or duplicate eligible relationship ID."
                    )

                seen_relationship_ids.add(item.id)

            else:
                relationship = PlanEligibleRelationship(plan_id = plan.id)

            relationship.relationship_type = item.relationship_type
            relationship.is_active = item.is_active
            relationship.min_age = item.min_age
            relationship.max_age = item.max_age

            updated_relationships.append(relationship)

        plan.eligible_relationships = updated_relationships

        # 2. Update pricing rules
        existing_rules = {
            rule.id: rule for rule in plan.pricing_rules
        }

        updated_rules = []
        seen_rule_ids = set()

        for item in data.pricing_rules:
            if item.id:
                rule = existing_rules.get(item.id)

                if not rule or item.id in seen_rule_ids:
                    raise HTTPException(
                        status_code=400,
                        detail="Invalid or duplicate pricing rule ID."
                    )

                seen_rule_ids.add(item.id)

            else:
                rule = PlanPricingRule()
                db.add(rule)

            rule.min_age = item.min_age
            rule.max_age = item.max_age
            rule.coverage_amount = item.coverage_amount
            rule.duration_months = item.duration_months
            rule.premium_frequency = item.premium_frequency
            rule.premium_amount = item.premium_amount
            rule.is_active = item.is_active

            updated_rules.append(rule)

        plan.pricing_rules = updated_rules

        # 3. Update benefits
        existing_benefits = {
            benefit.id: benefit for benefit in plan.benefits
        }

        updated_benefits = []
        seen_benefit_ids = set()

        for item in data.benefits:
            if item.id:
                benefit = existing_benefits.get(item.id)

                if not benefit or item.id in seen_benefit_ids:
                    raise HTTPException(
                        status_code=400,
                        detail="Invalid or duplicate benefit ID."
                    )

                seen_benefit_ids.add(item.id)

            else:
                benefit = PlanBenefit()
                db.add(benefit)

            benefit.benefit_name = item.benefit_name
            benefit.description = item.description
            benefit.is_included = item.is_included

            updated_benefits.append(benefit)

        plan.benefits = updated_benefits

        # 4. Update conditions
        existing_conditions = {
            condition.id: condition for condition in plan.conditions
        }

        updated_conditions = []
        seen_condition_ids = set()

        for item in data.conditions:
            if item.id:
                condition = existing_conditions.get(item.id)

                if not condition or item.id in seen_condition_ids:
                    raise HTTPException(
                        status_code=400,
                        detail="Invalid or duplicate condition ID."
                    )

                seen_condition_ids.add(item.id)

            else:
                condition = PlanCondition()
                db.add(condition)

            condition.condition_type = item.condition_type
            condition.condition_value = item.condition_value
            condition.description = item.description

            updated_conditions.append(condition)

        plan.conditions = updated_conditions

        # 5. Update illness coverages
        existing_illnesses = {
            illness.id: illness for illness in plan.illness_coverages
        }

        updated_illnesses = []
        seen_illness_ids = set()

        for item in data.illness_coverages:
            if item.id:
                illness = existing_illnesses.get(item.id)

                if not illness or item.id in seen_illness_ids:
                    raise HTTPException(
                        status_code=400,
                        detail="Invalid or duplicate illness coverage ID."
                    )

                seen_illness_ids.add(item.id)

            else:
                illness = PlanIllnessCoverage()
                db.add(illness)

            illness.illness_name = item.illness_name
            illness.category = item.category
            illness.is_covered = item.is_covered
            illness.coverage_limit = item.coverage_limit
            illness.waiting_period_months = item.waiting_period_months
            illness.notes = item.notes

            updated_illnesses.append(illness)

        plan.illness_coverages = updated_illnesses

        db.commit()
        db.refresh(plan)

        return {
            "message": "Insurance plan updated successfully.",
            "plan": {
                "id": str(plan.id),
                "name": plan.name,
                "description": plan.description,
                "plan_type": plan.plan_type,
                "min_entry_age": plan.min_entry_age,
                "max_entry_age": plan.max_entry_age,
                "duration_months": plan.duration_months,
                "is_active": plan.is_active,

                "family_config": {
                    "min_members": plan.family_config.min_members,
                    "max_members": plan.family_config.max_members,
                    "coverage_type": plan.family_config.coverage_type,
                    "is_active": plan.family_config.is_active,
                } if plan.family_config else None,

                "eligible_relationships": [
                    {
                        "id": str(item.id),
                        "relationship_type": item.relationship_type,
                        "is_active": item.is_active,
                        "min_age": item.min_age,
                        "max_age": item.max_age,
                    }
                    for item in plan.eligible_relationships
                ],
            },
        }

    except Exception:
        db.rollback()
        raise