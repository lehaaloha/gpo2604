"""Бизнес-логика прохождения тестов: проверка ответов, завершение, истечение времени."""
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models.testing import (
    Answer, Question, QuestionBank, TestingSession,
    QUESTION_TEXT, SESSION_CHECKED, SESSION_IN_PROGRESS, SESSION_IN_REVIEW,
)
from app.services.assessment import assess_text

FINISHED_STATUSES = {SESSION_IN_REVIEW, SESSION_CHECKED}


def now() -> datetime:
    return datetime.now(timezone.utc)


def is_expired(session: TestingSession) -> bool:
    return (
        session.status == SESSION_IN_PROGRESS
        and session.deadline is not None
        and session.deadline <= now()
    )


def load_questions(db: Session, survey_id: int) -> list[Question]:
    """Вопросы опроса по порядку, сразу с текстом из банка и вариантами ответа."""
    return list(
        db.scalars(
            select(Question)
            .where(Question.survey_id == survey_id)
            .options(selectinload(Question.bank).selectinload(QuestionBank.options))
            .order_by(Question.order, Question.id)
        )
    )


def load_answers(db: Session, session_id: int) -> dict[int, Answer]:
    """Ответы сессии в виде {question_id: Answer}."""
    answers = db.scalars(
        select(Answer)
        .where(Answer.session_id == session_id)
        .options(selectinload(Answer.selected_options), joinedload(Answer.ai_assessment))
    )
    return {a.question_id: a for a in answers}


def is_answered(question: Question, answer: Answer | None) -> bool:
    if answer is None:
        return False
    if question.bank.type == QUESTION_TEXT:
        return bool((answer.content or "").strip())
    return len(answer.selected_options) > 0


def finish_session(db: Session, session: TestingSession) -> None:
    """Оценивает сохранённые ответы и завершает заблокированную сессию."""
    finished_at = now()
    questions = load_questions(db, session.survey_id)
    answers = load_answers(db, session.id)

    score = 0
    max_score = 0
    needs_review = False
    for q in questions:
        answer = answers.get(q.id)
        if q.bank.type == QUESTION_TEXT:
            if answer is not None and (answer.content or "").strip():
                assessment = assess_text(
                    q.bank.reference_answer, answer.content,
                    accept_reference_span=q.bank.sberquad_id is not None,
                )
                answer.ai_assessment = assessment
                needs_review |= assessment.score is None
            continue
        correct = {o.id for o in q.bank.options if o.is_correct}
        if not correct:
            continue  # вопрос без верного варианта в баллы не идёт
        max_score += 1
        chosen = {o.id for o in answer.selected_options} if answer else set()
        if chosen == correct:
            score += 1

    session.score = score
    session.max_score = max_score
    session.finished_at = finished_at
    session.status = SESSION_IN_REVIEW if needs_review else SESSION_CHECKED
    db.commit()
