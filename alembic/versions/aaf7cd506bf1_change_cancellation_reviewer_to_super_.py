"""change cancellation reviewer to super admin

Revision ID: aaf7cd506bf1
Revises: 39c8617c5c4d
Create Date: 2026-12-01 17:35:15.460058

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "aaf7cd506bf1"
down_revision: Union[str, Sequence[str], None] = "39c8617c5c4d"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Remove the existing foreign key referencing users.id
    op.drop_constraint(
        "policy_cancellation_requests_reviewed_by_fkey",
        "policy_cancellation_requests",
        type_="foreignkey",
    )

    # Add reviewer role column
    op.add_column(
        "policy_cancellation_requests",
        sa.Column("reviewed_by_role", sa.String(length=30), nullable=True),
    )

    # Preserve the role of existing reviewers
    op.execute("""
        UPDATE policy_cancellation_requests
        SET reviewed_by_role = 'admin'
        WHERE reviewed_by IS NOT NULL
    """)


def downgrade() -> None:
    # Remove reviewer role column
    op.drop_column(
        "policy_cancellation_requests",
        "reviewed_by_role",
    )

    # Restore the original foreign key
    op.create_foreign_key(
        "policy_cancellation_requests_reviewed_by_fkey",
        "policy_cancellation_requests",
        "users",
        ["reviewed_by"],
        ["id"],
    )