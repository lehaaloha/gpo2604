from datetime import datetime

from pydantic import BaseModel, Field


class TestListItem(BaseModel):
    session_id: int
    title: str
    vacancy: str
    questions_count: int
    time_limit_minutes: int
    status: str  # available | in_progress | in_review | checked


class OptionOut(BaseModel):
    id: int
    text: str


class QuestionOut(BaseModel):
    id: int
    text: str
    type: str  # single_choice | multiple_choice | text
    required: bool
    options: list[OptionOut]
    context: str | None = None


class AnswerOut(BaseModel):
    question_id: int
    option_ids: list[int]
    text: str | None


class SessionOut(BaseModel):
    session_id: int
    title: str
    vacancy: str
    deadline: datetime
    questions: list[QuestionOut]
    answers: list[AnswerOut]


class AnswerIn(BaseModel):
    option_ids: list[int] = Field(default_factory=list)
    text: str | None = Field(default=None, max_length=10000)


class FinishOut(BaseModel):
    status: str


class TextAssessmentOut(BaseModel):
    question_id: int
    question: str
    status: str
    score: float | None = None  # от 0 до 100


class ResultOut(BaseModel):
    status: str  # in_review | checked
    message: str
    score: int | None = None
    max_score: int | None = None
    percent: int | None = None
    text_assessments: list[TextAssessmentOut] = Field(default_factory=list)
