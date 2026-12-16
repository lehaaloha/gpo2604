"""Expose the IT question bank and archive the general SberQuAD survey."""

from alembic import op


revision = "a813b2f6d401"
down_revision = "40a8130c960d"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE VIEW it_question_bank AS
        SELECT id, text, type, category, status, reference_answer, context, sberquad_id
        FROM question_bank
        WHERE status = 'active'
          AND category IN ('Backend-разработчик', 'Frontend-разработчик', 'DevOps-инженер', 'ИТ (SberQuAD)')
    """)
    op.execute("""
        UPDATE surveys SET status = 'archived'
        WHERE title = 'Понимание текста (SberQuAD)' AND status = 'published'
    """)


def downgrade() -> None:
    op.execute("""
        UPDATE surveys SET status = 'published'
        WHERE title = 'Понимание текста (SberQuAD)' AND status = 'archived'
    """)
    op.execute("DROP VIEW it_question_bank")
