"""add family insurance database structure

Revision ID: b2061e05cb90
Revises: 68118acd48c2
Create Date: 2026-12-09 18:46:37.881353

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b2061e05cb90'
down_revision: Union[str, Sequence[str], None] = '68118acd48c2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None



def upgrade() -> None:
    # Add family-specific dependent fields
    op.add_column(
        "application_dependents",
        sa.Column("relationship_type", sa.String(length=50), nullable=True)
    )
    op.add_column(
        "application_dependents",
        sa.Column("premium_amount", sa.Numeric(10, 2), nullable=True)
    )
    op.add_column(
        "application_dependents",
        sa.Column("coverage_amount", sa.Numeric(12, 2), nullable=True)
    )
    op.add_column(
        "application_dependents",
        sa.Column(
            "underwriting_status",
            sa.String(length=30),
            server_default="pending",
            nullable=False
        )
    )

    # Allow multiple dependents per application
    op.drop_constraint(
        "application_dependents_application_id_key",
        "application_dependents",
        type_="unique"
    )

    # Link disease declarations to individual dependents
    op.add_column(
        "policy_diseases",
        sa.Column("application_dependent_id", sa.UUID(), nullable=True)
    )

    op.create_foreign_key(
        "fk_policy_diseases_application_dependent_id",
        "policy_diseases",
        "application_dependents",
        ["application_dependent_id"],
        ["id"]
    )



def downgrade() -> None:
    op.drop_constraint(
        "fk_policy_diseases_application_dependent_id",
        "policy_diseases",
        type_="foreignkey"
    )

    op.drop_column("policy_diseases", "application_dependent_id")

    # Restore the original one-dependent-per-application constraint
    op.create_unique_constraint(
        "application_dependents_application_id_key",
        "application_dependents",
        ["application_id"]
    )

    op.drop_column("application_dependents", "underwriting_status")
    op.drop_column("application_dependents", "coverage_amount")
    op.drop_column("application_dependents", "premium_amount")
    op.drop_column("application_dependents", "relationship_type")

