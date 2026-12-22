"""rename disease premiun column

Revision ID: fa6618f3c38e
Revises: a230af34b62f
Create Date: 2026-12-21 21:19:22.582831

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'fa6618f3c38e'
down_revision: Union[str, Sequence[str], None] = 'a230af34b62f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None



def upgrade() -> None:
    op.alter_column(
        "insurance_applications",
        "disease_premiun",
        new_column_name="disease_premium",
        existing_type=sa.Numeric(precision=10, scale=2),
        existing_nullable=False,
    )


def downgrade() -> None:
    op.alter_column(
        "insurance_applications",
        "disease_premium",
        new_column_name="disease_premiun",
        existing_type=sa.Numeric(precision=10, scale=2),
        existing_nullable=False,
    )

