
"""create child pricing tables

Revision ID: 3b322a8acf51
Revises: 30a781f156a2
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "3b322a8acf51"
down_revision = "30a781f156a2"
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    existing_tables = inspector.get_table_names()

    if "child_pricing_categories" not in existing_tables:
        op.create_table(
            "child_pricing_categories",
            sa.Column(
                "id",
                postgresql.UUID(as_uuid=True),
                primary_key=True,
                nullable=False,
            ),
            sa.Column("category", sa.String(50), nullable=False, unique=True),
            sa.Column("base_premium", sa.Numeric(10, 2), nullable=False),
            sa.Column(
                "is_active",
                sa.Boolean(),
                nullable=False,
            ),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
            ),
        )

    if "child_age_band_rules" not in existing_tables:
        op.create_table(
            "child_age_band_rules",
            sa.Column(
                "id",
                postgresql.UUID(as_uuid=True),
                primary_key=True,
                nullable=False,
            ),
            sa.Column("min_age", sa.Integer(), nullable=False),
            sa.Column("max_age", sa.Integer(), nullable=True),
            sa.Column(
                "increase_percentage",
                sa.Numeric(5, 2),
                nullable=False,
            ),
            sa.Column(
                "is_active",
                sa.Boolean(),
                nullable=False,
            ),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
            ),
        )


def downgrade():
    # Intentionally retain these tables to avoid dropping
    # pre-existing tables and potentially deleting their data.
    pass
