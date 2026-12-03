"""Store reference answers and automated text assessments.

Revision ID: f26505c3814e
Revises: aaf87e9bd228
"""

import sqlalchemy as sa
from alembic import op

revision = "f26505c3814e"
down_revision = "aaf87e9bd228"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("question_bank", sa.Column("reference_answer", sa.Text()))
    op.add_column("ai_assessments", sa.Column("score", sa.Float()))
    op.add_column("ai_assessments", sa.Column("details", sa.JSON()))


def downgrade() -> None:
    op.drop_column("ai_assessments", "details")
    op.drop_column("ai_assessments", "score")
    op.drop_column("question_bank", "reference_answer")
