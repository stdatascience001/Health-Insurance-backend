
"""update payments table

Revision ID: a230af34b62f
Revises: 28db8f8b6ac3
Create Date: 2026-12-21 20:06:13.735705
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "a230af34b62f"
down_revision: Union[str, Sequence[str], None] = "28db8f8b6ac3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""

    # 1. Add transaction number as nullable initially.
    op.add_column(
        "payments",
        sa.Column(
            "transaction_number",
            sa.String(length=50),
            nullable=True,
        ),
    )

    # 2. Populate transaction numbers for existing records.
    op.execute("""
        UPDATE payments
        SET transaction_number =
            'TXN-' || UPPER(REPLACE(id::text, '-', ''))
        WHERE transaction_number IS NULL
    """)

    # 3. Make transaction number mandatory.
    op.alter_column(
        "payments",
        "transaction_number",
        existing_type=sa.String(length=50),
        nullable=False,
    )

    # 4. Add Stripe tracking columns.
    op.add_column(
        "payments",
        sa.Column(
            "stripe_session_id",
            sa.String(length=255),
            nullable=True,
        ),
    )

    op.add_column(
        "payments",
        sa.Column(
            "stripe_payment_intent_id",
            sa.String(length=255),
            nullable=True,
        ),
    )

    # 5. Remove old unique constraints.
    op.drop_constraint(
        op.f("payments_gateway_order_id_key"),
        "payments",
        type_="unique",
    )

    op.drop_constraint(
        op.f("payments_gateway_payment_id_key"),
        "payments",
        type_="unique",
    )

    op.drop_constraint(
        op.f("payments_idempotency_key_key"),
        "payments",
        type_="unique",
    )

    op.drop_constraint(
        op.f("payments_policy_id_key"),
        "payments",
        type_="unique",
    )

    # 6. Recreate unique policy constraint.
    op.create_unique_constraint(
        "uq_payments_policy_id",
        "payments",
        ["policy_id"],
    )

    # 7. Add transaction number index.
    op.create_index(
        op.f("ix_payments_transaction_number"),
        "payments",
        ["transaction_number"],
        unique=True,
    )

    # 8. Add Stripe unique constraints.
    op.create_unique_constraint(
        "uq_payments_stripe_payment_intent_id",
        "payments",
        ["stripe_payment_intent_id"],
    )

    op.create_unique_constraint(
        "uq_payments_stripe_session_id",
        "payments",
        ["stripe_session_id"],
    )

    # 9. Remove obsolete payment columns.
    # Keep payment_gateway for Stripe and future PayPal support.
    op.drop_column("payments", "payment_method_type")
    op.drop_column("payments", "gateway_order_id")
    op.drop_column("payments", "idempotency_key")
    op.drop_column("payments", "failure_code")
    op.drop_column("payments", "failure_reason")
    op.drop_column("payments", "gateway_payment_id")

    # 10. Remove saved payment methods table.
    op.drop_index(
        op.f("ix_saved_payment_methods_customer_id"),
        table_name="saved_payment_methods",
    )

    op.drop_table("saved_payment_methods")


def downgrade() -> None:
    """Downgrade schema."""

    # 1. Restore removed payment columns.
    op.add_column(
        "payments",
        sa.Column(
            "gateway_payment_id",
            sa.VARCHAR(length=255),
            nullable=True,
        ),
    )

    op.add_column(
        "payments",
        sa.Column(
            "failure_reason",
            sa.VARCHAR(length=500),
            nullable=True,
        ),
    )

    op.add_column(
        "payments",
        sa.Column(
            "failure_code",
            sa.VARCHAR(length=100),
            nullable=True,
        ),
    )

    op.add_column(
        "payments",
        sa.Column(
            "idempotency_key",
            sa.VARCHAR(length=255),
            nullable=True,
        ),
    )

    op.add_column(
        "payments",
        sa.Column(
            "gateway_order_id",
            sa.VARCHAR(length=255),
            nullable=True,
        ),
    )

    op.add_column(
        "payments",
        sa.Column(
            "payment_method_type",
            sa.VARCHAR(length=30),
            nullable=True,
        ),
    )

    # 2. Populate mandatory fields for existing payment records.
    op.execute("""
        UPDATE payments
        SET idempotency_key =
            'DOWNGRADE-' || UPPER(REPLACE(id::text, '-', ''))
        WHERE idempotency_key IS NULL
    """)

    op.execute("""
        UPDATE payments
        SET payment_method_type = 'new_card'
        WHERE payment_method_type IS NULL
    """)

    op.alter_column(
        "payments",
        "idempotency_key",
        existing_type=sa.VARCHAR(length=255),
        nullable=False,
    )

    op.alter_column(
        "payments",
        "payment_method_type",
        existing_type=sa.VARCHAR(length=30),
        nullable=False,
    )

    # payment_gateway was preserved during upgrade.

    # 3. Remove new Stripe unique constraints.
    op.drop_constraint(
        "uq_payments_stripe_payment_intent_id",
        "payments",
        type_="unique",
    )

    op.drop_constraint(
        "uq_payments_stripe_session_id",
        "payments",
        type_="unique",
    )

    # 4. Remove the new policy constraint.
    op.drop_constraint(
        "uq_payments_policy_id",
        "payments",
        type_="unique",
    )

    # 5. Restore old unique constraints.
    op.create_unique_constraint(
        op.f("payments_policy_id_key"),
        "payments",
        ["policy_id"],
    )

    op.create_unique_constraint(
        op.f("payments_idempotency_key_key"),
        "payments",
        ["idempotency_key"],
    )

    op.create_unique_constraint(
        op.f("payments_gateway_payment_id_key"),
        "payments",
        ["gateway_payment_id"],
    )

    op.create_unique_constraint(
        op.f("payments_gateway_order_id_key"),
        "payments",
        ["gateway_order_id"],
    )

    # 6. Remove transaction number index.
    op.drop_index(
        op.f("ix_payments_transaction_number"),
        table_name="payments",
    )

    # 7. Remove new Stripe and transaction columns.
    op.drop_column(
        "payments",
        "stripe_payment_intent_id",
    )

    op.drop_column(
        "payments",
        "stripe_session_id",
    )

    op.drop_column(
        "payments",
        "transaction_number",
    )

    # 8. Restore saved payment methods table.
    op.create_table(
        "saved_payment_methods",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("customer_id", sa.UUID(), nullable=False),
        sa.Column("payment_gateway", sa.String(length=20), nullable=False),
        sa.Column("gateway_customer_id", sa.String(length=255), nullable=True),
        sa.Column("gateway_payment_method_id", sa.String(length=255), nullable=True),
        sa.Column("method_type", sa.String(length=30), nullable=False),
        sa.Column("card_brand", sa.String(length=30), nullable=True),
        sa.Column("card_last_four", sa.String(length=4), nullable=True),
        sa.Column("card_exp_month", sa.Integer(), nullable=True),
        sa.Column("card_exp_year", sa.Integer(), nullable=True),
        sa.Column(
            "is_default",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["customers.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "payment_gateway",
            "gateway_payment_method_id",
            name="uq_gateway_payment_method",
        ),
    )

    op.create_index(
        op.f("ix_saved_payment_methods_customer_id"),
        "saved_payment_methods",
        ["customer_id"],
        unique=False,
    )
