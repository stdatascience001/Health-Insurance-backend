"""Add google subject to the user

Revision ID: 701cf1fa478c
Revises: c9ac22db298c
Create Date: 2026-12-15 17:51:03.340949

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "701cf1fa478c"
down_revision: Union[str, Sequence[str], None] = "c9ac22db298c"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users", sa.Column("google_sub", sa.String(length=255), nullable=True)
    )

    op.create_unique_constraint("uq_users_google_sub", "users", ["google_sub"])
    # ### end Alembic commands ###


def downgrade() -> None:
    op.drop_constraint("uq_users_google_sub", "users", type_="unique")

    op.drop_column("users", "google_sub")
    # ### end Alembic commands ###
