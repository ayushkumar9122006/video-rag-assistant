"""Allow transcripts made by speech-to-text.

Revision ID: 0005
Revises: 0004
"""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def _sources(values: str) -> None:
    op.drop_constraint(op.f("ck_transcripts_source"), "transcripts")
    op.create_check_constraint(
        op.f("ck_transcripts_source"), "transcripts", f"source IN ({values})"
    )


def upgrade() -> None:
    _sources("'upload', 'autofetch', 'speech'")


def downgrade() -> None:
    op.execute("DELETE FROM transcripts WHERE source = 'speech'")
    _sources("'upload', 'autofetch'")
