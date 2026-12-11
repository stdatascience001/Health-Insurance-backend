"""add family member reference to policy diseases

Revision ID: 413a58604721
Revises: f98b40170aed
Create Date: 2026-12-11 14:58:28.200879

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '413a58604721'
down_revision: Union[str, Sequence[str], None] = 'f98b40170aed'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'policy_diseases',
        sa.Column('family_member_id', sa.UUID(), nullable=True)
    )

    op.create_foreign_key(
        'fk_policy_diseases_family_member_id',
        'policy_diseases',
        'application_family_members',
        ['family_member_id'],
        ['id'],
        ondelete='CASCADE'
    )


def downgrade() -> None:
    op.drop_constraint(
        'fk_policy_diseases_family_member_id',
        'policy_diseases',
        type_='foreignkey'
    )

    op.drop_column('policy_diseases', 'family_member_id')
    # ### end Alembic commands ###
