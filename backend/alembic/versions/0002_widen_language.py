"""widen transcriptions.language (e.g. 'kn+en+hi')

Revision ID: 0002
Revises: 0001
"""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("transcriptions", "language", existing_type=sa.String(16), type_=sa.String(64), existing_nullable=True)


def downgrade() -> None:
    op.alter_column("transcriptions", "language", existing_type=sa.String(64), type_=sa.String(16), existing_nullable=True)
