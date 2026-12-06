"""Store the context and source id of SberQuAD questions.

Revision ID: 40a8130c960d
Revises: f26505c3814e
"""

import sqlalchemy as sa
from alembic import op


revision = "40a8130c960d"
down_revision = "f26505c3814e"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("question_bank", sa.Column("context", sa.Text()))
    op.add_column("question_bank", sa.Column("sberquad_id", sa.Integer()))
    op.create_unique_constraint("uq_question_bank_sberquad_id", "question_bank", ["sberquad_id"])


def downgrade() -> None:
    op.drop_constraint("uq_question_bank_sberquad_id", "question_bank", type_="unique")
    op.drop_column("question_bank", "sberquad_id")
    op.drop_column("question_bank", "context")
