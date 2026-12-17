from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core.deps import get_current_candidate
from app.database import get_db
from app.models.application import Application
from app.models.testing import (
    Answer, Question, Survey, TestingSession,
    QUESTION_MULTIPLE, QUESTION_SINGLE, QUESTION_TEXT,
    SESSION_AVAILABLE, SESSION_IN_PROGRESS, SESSION_IN_REVIEW,
)
from app.models.user import Candidate
from app.models.vacancy import Vacancy
from app.schemas.tests import (
    AnswerIn, AnswerOut, FinishOut, OptionOut, QuestionOut, ResultOut,
    SessionOut, TestListItem, TextAssessmentOut,
)
from app.services.testing import (
    FINISHED_STATUSES, finish_session, is_answered, is_expired, load_answers,
    load_questions, now,
)

router = APIRouter(prefix="/api/tests", tags=["tests"])


def _get_own_session(db: Session, session_id: int, candidate: Candidate, lock: bool = False) -> TestingSession:
    """Сессия по id, только если она принадлежит текущему кандидату (иначе 404)."""
    stmt = (
        select(TestingSession)
        .join(Application, Application.id == TestingSession.application_id)
        .where(TestingSession.id == session_id, Application.candidate_id == candidate.id)
    )
    if lock:
        stmt = stmt.with_for_update(of=TestingSession)  # защита от гонок параллельных запросов
    session = db.scalar(stmt)
    if session is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Тестирование не найдено")
    return session


def _expire_if_needed(db: Session, session: TestingSession) -> None:
    """Если время вышло, а сессия ещё идёт — завершаем её автоматически."""
    if is_expired(session):
        finish_session(db, session)


def _session_payload(db: Session, session: TestingSession) -> SessionOut:
    survey = db.get(Survey, session.survey_id)
    vacancy = db.get(Vacancy, survey.vacancy_id)
    questions = load_questions(db, session.survey_id)
    answers = load_answers(db, session.id)
    return SessionOut(
        session_id=session.id,
        title=survey.title,
        vacancy=vacancy.title,
        deadline=session.deadline,
        questions=[
            QuestionOut(
                id=q.id,
                text=q.bank.text,
                context=q.bank.context,
                type=q.bank.type,
                required=q.required,
                # is_correct клиенту не отдаём
                options=[OptionOut(id=o.id, text=o.text) for o in q.bank.options],
            )
            for q in questions
        ],
        answers=[
            AnswerOut(
                question_id=a.question_id,
                option_ids=sorted(o.id for o in a.selected_options),
                text=a.content,
            )
            for a in answers.values()
        ],
    )


@router.get("/my", response_model=list[TestListItem])
def my_tests(candidate: Candidate = Depends(get_current_candidate), db: Session = Depends(get_db)):
    # Сначала завершаем сессии с истёкшим временем, чтобы в списке был верный статус
    stale_ids = db.scalars(
        select(TestingSession.id)
        .join(Application, Application.id == TestingSession.application_id)
        .where(
            Application.candidate_id == candidate.id,
            TestingSession.status == SESSION_IN_PROGRESS,
            TestingSession.deadline <= now(),
        )
    ).all()
    for session_id in stale_ids:
        session = _get_own_session(db, session_id, candidate, lock=True)
        _expire_if_needed(db, session)

    rows = db.execute(
        select(TestingSession, Survey, Vacancy, func.count(Question.id))
        .join(Application, Application.id == TestingSession.application_id)
        .join(Survey, Survey.id == TestingSession.survey_id)
        .join(Vacancy, Vacancy.id == Survey.vacancy_id)
        .outerjoin(Question, Question.survey_id == Survey.id)
        .where(
            Application.candidate_id == candidate.id,
            (Survey.status != "archived") | (TestingSession.status != SESSION_AVAILABLE),
        )
        .group_by(TestingSession.id, Survey.id, Vacancy.id)
        .order_by(TestingSession.id)
    ).all()

    return [
        TestListItem(
            session_id=s.id,
            title=survey.title,
            vacancy=vacancy.title,
            questions_count=count,
            time_limit_minutes=survey.time_limit_minutes,
            status=s.status,
        )
        for s, survey, vacancy, count in rows
    ]


@router.post("/{session_id}/start", response_model=SessionOut)
def start_test(session_id: int, candidate: Candidate = Depends(get_current_candidate), db: Session = Depends(get_db)):
    """Запускает тест (или возвращает уже идущий — чтобы можно было продолжить после перезагрузки страницы)."""
    session = _get_own_session(db, session_id, candidate, lock=True)
    _expire_if_needed(db, session)

    if session.status in FINISHED_STATUSES:
        raise HTTPException(status.HTTP_409_CONFLICT, "Тестирование уже завершено")

    if session.status == SESSION_AVAILABLE:
        survey = db.get(Survey, session.survey_id)
        if survey.status == "archived":
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Тестирование не найдено")
        has_questions = db.scalar(select(func.count(Question.id)).where(Question.survey_id == survey.id))
        if not has_questions:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "В этом тестировании пока нет вопросов")
        session.started_at = now()
        session.deadline = session.started_at + timedelta(minutes=survey.time_limit_minutes)
        session.status = SESSION_IN_PROGRESS
        db.commit()

    return _session_payload(db, session)


@router.put("/{session_id}/answers/{question_id}", response_model=AnswerOut)
def save_answer(
    session_id: int,
    question_id: int,
    data: AnswerIn,
    candidate: Candidate = Depends(get_current_candidate),
    db: Session = Depends(get_db),
):
    session = _get_own_session(db, session_id, candidate, lock=True)
    _expire_if_needed(db, session)
    if session.status != SESSION_IN_PROGRESS:
        raise HTTPException(status.HTTP_409_CONFLICT, "Тестирование не идёт")

    question = next((q for q in load_questions(db, session.survey_id) if q.id == question_id), None)
    if question is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Вопрос не найден в этом тестировании")

    qtype = question.bank.type
    chosen_ids = set(data.option_ids)
    if qtype == QUESTION_TEXT:
        chosen_options = []
    else:
        valid = {o.id: o for o in question.bank.options}
        if not chosen_ids <= valid.keys():
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Недопустимый вариант ответа")
        if qtype == QUESTION_SINGLE and len(chosen_ids) > 1:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "В этом вопросе можно выбрать только один вариант")
        chosen_options = [valid[i] for i in chosen_ids]

    # Гарантируем, что строка ответа существует (безопасно при параллельных запросах), затем обновляем
    db.execute(
        pg_insert(Answer)
        .values(session_id=session.id, question_id=question.id)
        .on_conflict_do_nothing(constraint="uq_answer_session_question")
    )
    answer = db.scalar(
        select(Answer)
        .where(Answer.session_id == session.id, Answer.question_id == question.id)
        .with_for_update()
    )
    answer.content = data.text if qtype == QUESTION_TEXT else None
    answer.selected_options = chosen_options
    db.commit()
    db.refresh(answer)

    return AnswerOut(
        question_id=question.id,
        option_ids=sorted(o.id for o in answer.selected_options),
        text=answer.content,
    )


@router.post("/{session_id}/finish", response_model=FinishOut)
def finish_test(session_id: int, candidate: Candidate = Depends(get_current_candidate), db: Session = Depends(get_db)):
    session = _get_own_session(db, session_id, candidate, lock=True)
    if session.status in FINISHED_STATUSES:
        return FinishOut(status=session.status)

    if session.status != SESSION_IN_PROGRESS:
        raise HTTPException(status.HTTP_409_CONFLICT, "Тестирование не идёт")

    # Если время не вышло — обязательные вопросы должны быть отвечены.
    # Если вышло — завершаем как есть, иначе кандидат застрянет в цикле.
    if not is_expired(session):
        questions = load_questions(db, session.survey_id)
        answers = load_answers(db, session.id)
        missing = [q.id for q in questions if q.required and not is_answered(q, answers.get(q.id))]
        if missing:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                {"message": "Не на все обязательные вопросы есть ответ", "missing_question_ids": missing},
            )

    finish_session(db, session)
    return FinishOut(status=session.status)


@router.get("/{session_id}/result", response_model=ResultOut)
def get_result(session_id: int, candidate: Candidate = Depends(get_current_candidate), db: Session = Depends(get_db)):
    session = _get_own_session(db, session_id, candidate, lock=True)
    _expire_if_needed(db, session)

    if session.status not in FINISHED_STATUSES:
        raise HTTPException(status.HTTP_409_CONFLICT, "Тестирование ещё не завершено")

    text_assessments = []
    answers = load_answers(db, session.id)
    for question in load_questions(db, session.survey_id):
        if question.bank.type != QUESTION_TEXT:
            continue
        answer = answers.get(question.id)
        assessment = answer.ai_assessment if answer else None
        fallback_status = "pending" if answer and (answer.content or "").strip() else "unanswered"
        text_assessments.append(TextAssessmentOut(
            question_id=question.id,
            question=question.bank.text,
            status=assessment.status if assessment else fallback_status,
            score=assessment.score if assessment and assessment.score is not None else 0.0,
        ))

    percent = round(session.score / session.max_score * 100) if session.max_score else 0
    message = "Тестирование завершено."
    if session.status == SESSION_IN_REVIEW:
        message = "Тестирование завершено. Некоторые открытые ответы требуют дополнительной проверки."
    return ResultOut(
        status=session.status,
        message=message,
        score=session.score,
        max_score=session.max_score,
        percent=percent,
        text_assessments=text_assessments,
    )
