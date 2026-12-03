"""add premium breakdown to insurance applications

Revision ID: 4cbf35c15939
Revises: 3b322a8acf51
Create Date: 2026-12-03 20:23:26.412693

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '4cbf35c15939'
down_revision: Union[str, Sequence[str], None] = '3b322a8acf51'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None



def upgrade() -> None:
    # Add columns temporarily as nullable
    op.add_column(
        "insurance_applications",
        sa.Column("primary_premium", sa.Numeric(10, 2), nullable=True),
    )

    op.add_column(
        "insurance_applications",
        sa.Column("child_premium", sa.Numeric(10, 2), nullable=True),
    )

    # Backfill existing applications
    op.execute("""
        UPDATE insurance_applications
        SET primary_premium = premium_amount,
            child_premium = 0.00
    """)

    # Make both columns non-nullable
    op.alter_column(
        "insurance_applications",
        "primary_premium",
        existing_type=sa.Numeric(10, 2),
        nullable=False,
    )

    op.alter_column(
        "insurance_applications",
        "child_premium",
        existing_type=sa.Numeric(10, 2),
        nullable=False,
    )


def downgrade() -> None:
    op.drop_column("insurance_applications", "child_premium")
    op.drop_column("insurance_applications", "primary_premium")

