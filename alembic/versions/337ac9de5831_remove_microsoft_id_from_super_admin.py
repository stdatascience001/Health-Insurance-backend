
"""remove microsoft id from super admin"""

from alembic import op
import sqlalchemy as sa


revision = "337ac9de5831"
down_revision = "72d500eaef29"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint(
        "uq_super_admin_microsoft_user_id",
        "super_admins",
        type_="unique",
    )

    op.drop_column(
        "super_admins",
        "microsoft_user_id",
    )


def downgrade() -> None:
    op.add_column(
        "super_admins",
        sa.Column(
            "microsoft_user_id",
            sa.String(length=100),
            nullable=True,
        ),
    )

    op.create_unique_constraint(
        "uq_super_admin_microsoft_user_id",
        "super_admins",
        ["microsoft_user_id"],
    )
