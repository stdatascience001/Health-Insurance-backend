
from decimal import Decimal

from app.database.connection import SessionLocal
from app.models.child_pricing_category import ChildPricingCategory
from app.models.child_age_band_rule import ChildAgeBandRule


def seed_child_pricing():
    db = SessionLocal()

    try:
        # 1. Insert pricing categories
        categories = [
            ("initially_included", Decimal("3000.00")),
            ("separately_added", Decimal("3500.00")),
        ]

        for category, premium in categories:
            existing = db.query(ChildPricingCategory).filter_by(
                category=category
            ).first()

            if not existing:
                db.add(
                    ChildPricingCategory(
                        category=category,
                        base_premium=premium,
                        is_active=True,
                    )
                )

        # 2. Insert age-band rules
        age_bands = [
            (6, 10, Decimal("0.00")),
            (11, 15, Decimal("3.00")),
            (16, 20, Decimal("3.00")),
            (21, 35, Decimal("5.00")),
            (36, 40, Decimal("5.00")),
            (41, 45, Decimal("6.00")),
            (46, 50, Decimal("6.00")),
            (51, None, Decimal("7.00")),
        ]

        for min_age, max_age, percentage in age_bands:
            existing = db.query(ChildAgeBandRule).filter_by(
                min_age=min_age
            ).first()

            if not existing:
                db.add(
                    ChildAgeBandRule(
                        min_age=min_age,
                        max_age=max_age,
                        increase_percentage=percentage,
                        is_active=True,
                    )
                )

        db.commit()
        print("Child pricing configuration seeded successfully.")

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    seed_child_pricing()
