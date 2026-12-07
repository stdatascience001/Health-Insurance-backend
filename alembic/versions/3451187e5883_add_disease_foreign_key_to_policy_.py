"""add disease foreign key to policy diseases

Revision ID: 3451187e5883
Revises: 4d3241f61549
Create Date: 2026-12-07 18:31:28.471885

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '3451187e5883'
down_revision: Union[str, Sequence[str], None] = '4d3241f61549'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "policy_diseases",
        sa.Column("disease_id", sa.UUID(), nullable=True),
    )

    op.create_foreign_key(
        "fk_policy_diseases_disease_id",
        "policy_diseases",
        "diseases",
        ["disease_id"],
        ["id"],
    )
    op.alter_column(
    "policy_diseases",
    "disease_id",
    existing_type=sa.UUID(),
    nullable=False,
)


def downgrade() -> None:
    op.drop_constraint(
        "fk_policy_diseases_disease_id",
        "policy_diseases",
        type_="foreignkey",
    )

    op.drop_column("policy_diseases", "disease_id")
    # ### end Alembic commands ###
