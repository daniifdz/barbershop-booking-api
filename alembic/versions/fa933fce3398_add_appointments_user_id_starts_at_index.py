"""add appointments user_id starts_at index

Revision ID: fa933fce3398
Revises: 85324e470e6a
Create Date: 2026-12-05 12:47:28.908671

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'fa933fce3398'
down_revision: Union[str, Sequence[str], None] = '85324e470e6a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index(
        "ix_appointments_user_id_starts_at",
        "appointments",
        ["user_id", "starts_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_appointments_user_id_starts_at", table_name="appointments")
