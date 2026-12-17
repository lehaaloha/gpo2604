from datetime import datetime

from sqlalchemy import (
    BigInteger, String, Text, Integer, Boolean, ForeignKey, TIMESTAMP, Column, Table,
    UniqueConstraint, func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.ai_assessment import AiAssessment

# Типы вопросов (QuestionBank.type), с которыми работает фронтенд
QUESTION_SINGLE = "single_choice"
QUESTION_MULTIPLE = "multiple_choice"
QUESTION_TEXT = "text"

# Статусы сессии тестирования (TestingSession.status) — совпадают с фронтендом
SESSION_AVAILABLE = "available"      # назначена, ещё не начата
SESSION_IN_PROGRESS = "in_progress"  # идёт, таймер запущен
SESSION_IN_REVIEW = "in_review"      # статус ранее завершённых попыток
SESSION_CHECKED = "checked"          # завершена и полностью проверена


class Survey(Base):
    """Опрос — набор вопросов, привязанный к конкретной вакансии."""

    __tablename__ = "surveys"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    vacancy_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("vacancies.id"), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=True)
    time_limit_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="draft")

    questions: Mapped[list["Question"]] = relationship(
        back_populates="survey", order_by="Question.order"
    )


class QuestionBank(Base):
    """Банк вопросов — общий пул вопросов, не привязанный к конкретному опросу."""

    __tablename__ = "question_bank"
    __table_args__ = (UniqueConstraint("sberquad_id", name="uq_question_bank_sberquad_id"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    type: Mapped[str] = mapped_column(String(50), nullable=False)      # single_choice | multiple_choice | text
    category: Mapped[str] = mapped_column(String(100), nullable=True)  # напр. Python, SQL, алгоритмы
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="active")
    reference_answer: Mapped[str | None] = mapped_column(Text)
    context: Mapped[str | None] = mapped_column(Text)
    sberquad_id: Mapped[int | None] = mapped_column(Integer)

    options: Mapped[list["QuestionOption"]] = relationship(
        back_populates="question_bank", order_by="QuestionOption.order", cascade="all, delete-orphan"
    )


class QuestionOption(Base):
    """Вариант ответа к вопросу из банка (для вопросов с выбором)."""

    __tablename__ = "question_options"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    question_bank_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("question_bank.id", ondelete="CASCADE"), nullable=False
    )
    text: Mapped[str] = mapped_column(String(500), nullable=False)
    is_correct: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    question_bank: Mapped["QuestionBank"] = relationship(back_populates="options")


class Question(Base):
    """Связка: какой вопрос из банка входит в какой опрос, и в каком порядке."""

    __tablename__ = "questions"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    question_bank_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("question_bank.id"), nullable=False)
    survey_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("surveys.id"), nullable=False)
    order: Mapped[int] = mapped_column(Integer, nullable=False)
    required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    survey: Mapped["Survey"] = relationship(back_populates="questions")
    bank: Mapped["QuestionBank"] = relationship()


class TestingSession(Base):
    """
    Конкретная попытка кандидата пройти опрос в рамках его заявки.

    Жизненный цикл status: available -> in_progress -> checked.
    Для ранее завершённых попыток также поддерживается статус in_review.
    После старта deadline = started_at + лимит времени опроса.
    """

    __tablename__ = "testing_sessions"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    survey_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("surveys.id"), nullable=False)
    application_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("applications.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(50), nullable=False, default=SESSION_AVAILABLE)
    started_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    deadline: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    finished_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=True)
    score: Mapped[int] = mapped_column(Integer, nullable=True)      # баллы за вопросы с выбором
    max_score: Mapped[int] = mapped_column(Integer, nullable=True)

    survey: Mapped["Survey"] = relationship()
    answers: Mapped[list["Answer"]] = relationship(back_populates="session")


# Какие варианты выбрал кандидат в конкретном ответе
answer_options = Table(
    "answer_options",
    Base.metadata,
    Column("answer_id", BigInteger, ForeignKey("answers.id", ondelete="CASCADE"), primary_key=True),
    Column("option_id", BigInteger, ForeignKey("question_options.id", ondelete="CASCADE"), primary_key=True),
)


class Answer(Base):
    """
    Ответ кандидата на конкретный вопрос в рамках конкретной сессии.
    Один ответ на пару (сессия, вопрос). Для вопросов с выбором — selected_options,
    для открытых — content.
    """

    __tablename__ = "answers"
    __table_args__ = (UniqueConstraint("session_id", "question_id", name="uq_answer_session_question"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    session_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("testing_sessions.id"), nullable=False)
    question_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("questions.id"), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=True)  # текст открытого ответа
    ai_assessment_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("ai_assessments.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())

    session: Mapped["TestingSession"] = relationship(back_populates="answers")
    selected_options: Mapped[list["QuestionOption"]] = relationship(secondary=answer_options)
    ai_assessment: Mapped[AiAssessment | None] = relationship()
