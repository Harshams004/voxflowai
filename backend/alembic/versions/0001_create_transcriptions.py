"""create transcriptions table

Revision ID: 0001
Revises:
"""
import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "transcriptions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("content", sa.Text(), nullable=False, server_default=""),
        sa.Column("language", sa.String(16), nullable=True),
        sa.Column("duration_seconds", sa.Float(), nullable=False, server_default="0"),
        sa.Column("word_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_transcriptions_created_at", "transcriptions", ["created_at"])
    op.create_index("ix_transcriptions_title", "transcriptions", ["title"])
    op.create_index("ix_transcriptions_language", "transcriptions", ["language"])
    if op.get_bind().dialect.name == "postgresql":
        # Trigram indexes make ILIKE '%term%' search on title/content fast.
        op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
        op.execute(
            "CREATE INDEX ix_transcriptions_content_trgm ON transcriptions USING gin (content gin_trgm_ops)"
        )
        op.execute(
            "CREATE INDEX ix_transcriptions_title_trgm ON transcriptions USING gin (title gin_trgm_ops)"
        )


def downgrade() -> None:
    op.drop_table("transcriptions")
