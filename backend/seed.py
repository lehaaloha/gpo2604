"""
Заполняет БД демо-данными для разработки:
  - по одному пользователю каждой роли (пароль у всех: 123456),
  - 3 вакансии, банк вопросов с вариантами ответов, 3 опроса,
  - 3 назначенных тестирования для candidate@test.ru.

Запуск (из папки backend, после `alembic upgrade head`):
    python seed.py                    — создать демо-данные (повторный запуск безопасен)
    python seed.py --sberquad          — добавить демо-тест с пятью вопросами из SberQuAD
    python seed.py --reset-sessions   — вернуть тестирования кандидата в состояние «Доступно»
"""
import argparse

from sqlalchemy import delete, select

from app.core.security import hash_password
from app.database import SessionLocal
from app.models import (
    AiAssessment, Answer, Application, Candidate, HRManager, Question, QuestionBank,
    QuestionOption, Survey, TestingSession, User, UserRole, Vacancy,
)
from app.models.testing import answer_options

PASSWORD = "123456"
CANDIDATE_EMAIL = "candidate@test.ru"
CONTROLLED_COMPONENT_QUESTION = "Объясните, чем управляемый компонент формы отличается от неуправляемого."
CONTROLLED_COMPONENT_REFERENCE = (
    "В управляемом компоненте значение поля хранится в состоянии React. "
    "В неуправляемом компоненте значение поля хранится в DOM."
)
SBERQUAD_SURVEY_TITLE = "Понимание ИТ-текстов (SberQuAD)"

USERS = [
    ("Тест Кандидат", CANDIDATE_EMAIL, UserRole.candidate),
    ("Тест HR", "hr@test.ru", UserRole.hr_manager),
    ("Тест Руководитель", "manager@test.ru", UserRole.manager),
    ("Тест Админ", "admin@test.ru", UserRole.admin),
]

# (вакансия, опрос, лимит минут, [(текст, тип, обязательный, [(вариант, верный), ...]), ...])
SURVEYS = [
    ("Backend-разработчик", "Python и основы бэкенда", 30, [
        ("Какой из типов данных в Python неизменяемый?", "single_choice", True,
         [("list", False), ("dict", False), ("tuple", True), ("set", False)]),
        ("Что вернёт выражение len([1, 2, 3])?", "single_choice", True,
         [("2", False), ("3", True), ("4", False), ("Ошибку", False)]),
        ("Какие из перечисленного являются HTTP-методами?", "multiple_choice", False,
         [("GET", True), ("POST", True), ("SEND", False), ("DELETE", True)]),
        ("Какая команда SQL выбирает данные из таблицы?", "single_choice", True,
         [("SELECT", True), ("GET", False), ("FETCH", False), ("PULL", False)]),
        ("Для чего в Python используется конструкция with?", "single_choice", True,
         [("Для управления ресурсами (например, автоматического закрытия файла)", True),
          ("Для объявления функции", False),
          ("Для импорта модуля", False),
          ("Для создания цикла", False)]),
    ]),
    ("Frontend-разработчик", "React и JavaScript", 25, [
        ("Какой хук React хранит состояние компонента?", "single_choice", True,
         [("useState", True), ("useEffect", False), ("useRef", False), ("useMemo", False)]),
        ("Какие значения в JavaScript считаются ложными (falsy)?", "multiple_choice", True,
         [("0", True), ("Пустая строка", True), ("Пустой массив []", False), ("null", True)]),
        ("Что делает метод Array.prototype.map?", "single_choice", True,
         [("Возвращает новый массив с результатами вызова функции для каждого элемента", True),
          ("Удаляет элементы из массива", False),
          ("Сортирует массив на месте", False),
          ("Проверяет, есть ли элемент в массиве", False)]),
        (CONTROLLED_COMPONENT_QUESTION, "text", True, []),
    ]),
    ("DevOps-инженер", "Linux, Git и Docker", 20, [
        ("Какая команда показывает запущенные контейнеры Docker?", "single_choice", True,
         [("docker ps", True), ("docker list", False), ("docker show", False), ("docker run -l", False)]),
        ("Какие из перечисленного являются командами Git?", "multiple_choice", True,
         [("commit", True), ("rebase", True), ("deploy", False), ("stash", True)]),
        ("Какой порт по умолчанию использует PostgreSQL?", "single_choice", True,
         [("3306", False), ("5432", True), ("6379", False), ("27017", False)]),
        ("Что означает CI в сочетании CI/CD?", "single_choice", True,
         [("Continuous Integration", True), ("Code Inspection", False),
          ("Cloud Infrastructure", False), ("Container Image", False)]),
    ]),
]


def create_users(db):
    for full_name, email, role in USERS:
        if db.scalar(select(User).where(User.email == email)):
            continue
        user = User(
            full_name=full_name, email=email, phone="+70000000000",
            password_hash=hash_password(PASSWORD), role=role,
        )
        if role == UserRole.candidate:
            user.candidate = Candidate()
        elif role == UserRole.hr_manager:
            user.hr_manager = HRManager()
        db.add(user)
    db.commit()


def create_content(db):
    candidate = demo_candidate(db)
    for vacancy_title, survey_title, minutes, questions in SURVEYS:
        existing_survey = db.scalar(select(Survey).where(Survey.title == survey_title))
        if existing_survey:
            if survey_title == "React и JavaScript":
                bank = db.scalar(
                    select(QuestionBank)
                    .join(Question, Question.question_bank_id == QuestionBank.id)
                    .where(Question.survey_id == existing_survey.id, QuestionBank.text == CONTROLLED_COMPONENT_QUESTION)
                )
                if bank is not None and bank.reference_answer is None:
                    bank.reference_answer = CONTROLLED_COMPONENT_REFERENCE
            continue

        vacancy = Vacancy(title=vacancy_title)
        db.add(vacancy)
        db.flush()
        survey = Survey(
            vacancy_id=vacancy.id, title=survey_title, time_limit_minutes=minutes, status="published",
            description=f"Тестирование для вакансии «{vacancy_title}»",
        )
        db.add(survey)
        db.flush()

        for order, (text, qtype, required, options) in enumerate(questions, start=1):
            bank = QuestionBank(text=text, type=qtype, category=vacancy_title)
            if text == CONTROLLED_COMPONENT_QUESTION:
                bank.reference_answer = CONTROLLED_COMPONENT_REFERENCE
            bank.options = [
                QuestionOption(text=t, is_correct=ok, order=i) for i, (t, ok) in enumerate(options, start=1)
            ]
            db.add(bank)
            db.flush()
            db.add(Question(question_bank_id=bank.id, survey_id=survey.id, order=order, required=required))

        application = Application(candidate_id=candidate.id, vacancy_id=vacancy.id)
        db.add(application)
        db.flush()
        db.add(TestingSession(survey_id=survey.id, application_id=application.id))
    db.commit()


def demo_candidate(db):
    return db.scalar(
        select(Candidate).join(User, User.id == Candidate.user_id).where(User.email == CANDIDATE_EMAIL)
    )


def create_sberquad_test(db):
    if db.scalar(select(Survey.id).where(Survey.title == SBERQUAD_SURVEY_TITLE)) is not None:
        return

    from app.answer_evaluation.sberquad import IT_CATEGORY, load_it_sberquad_questions, sample_sberquad_questions

    questions = load_it_sberquad_questions()
    sample = sample_sberquad_questions(questions)
    candidate = demo_candidate(db)
    vacancy = Vacancy(title="Демо SberQuAD")
    db.add(vacancy)
    db.flush()

    banks = {
        bank.sberquad_id: bank
        for bank in db.scalars(select(QuestionBank).where(QuestionBank.sberquad_id.in_([q.id for q in questions])))
    }
    for question in questions:
        bank = banks.get(question.id)
        if bank is None:
            bank = QuestionBank(
                text=question.question, type="text", context=question.context,
                reference_answer=question.reference, sberquad_id=question.id,
            )
            banks[question.id] = bank
            db.add(bank)
        bank.category = IT_CATEGORY

    survey = Survey(
        vacancy_id=vacancy.id, title=SBERQUAD_SURVEY_TITLE, time_limit_minutes=15, status="published",
        description="Прочитайте отрывки и ответьте на вопросы. Вопросы можно пропускать.",
    )
    for order, question in enumerate(sample, start=1):
        survey.questions.append(Question(bank=banks[question.id], order=order, required=False))

    application = Application(candidate_id=candidate.id, vacancy_id=vacancy.id)
    db.add_all([survey, application])
    db.flush()
    db.add(TestingSession(survey_id=survey.id, application_id=application.id))
    db.commit()


def reset_sessions(db):
    """Стирает ответы и возвращает все тестирования демо-кандидата в статус «Доступно»."""
    sessions = db.scalars(
        select(TestingSession)
        .join(Application, Application.id == TestingSession.application_id)
        .join(Survey, Survey.id == TestingSession.survey_id)
        .join(Candidate, Candidate.id == Application.candidate_id)
        .join(User, User.id == Candidate.user_id)
        .where(User.email == CANDIDATE_EMAIL, Survey.status != "archived")
    ).all()
    ids = [s.id for s in sessions]
    answer_ids = select(Answer.id).where(Answer.session_id.in_(ids))
    assessment_ids = list(db.scalars(
        select(Answer.ai_assessment_id).where(Answer.session_id.in_(ids), Answer.ai_assessment_id.is_not(None))
    ))
    db.execute(delete(answer_options).where(answer_options.c.answer_id.in_(answer_ids)))
    db.execute(delete(Answer).where(Answer.session_id.in_(ids)))
    db.execute(delete(AiAssessment).where(
        AiAssessment.id.in_(assessment_ids),
        ~select(Answer.id).where(Answer.ai_assessment_id == AiAssessment.id).exists(),
    ))
    for s in sessions:
        s.status = "available"
        s.started_at = s.deadline = s.finished_at = s.score = s.max_score = None
    db.commit()
    print(f"Сброшено тестирований: {len(sessions)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Подготовить локальные демо-данные.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--sberquad", action="store_true", help="Добавить тест из SberQuAD")
    mode.add_argument("--reset-sessions", action="store_true", help="Сбросить демо-попытки")
    args = parser.parse_args()
    with SessionLocal() as db:
        if args.reset_sessions:
            reset_sessions(db)
        else:
            create_users(db)
            create_content(db)
            if args.sberquad:
                create_sberquad_test(db)
            print("Готово. Логины: candidate@test.ru, hr@test.ru, manager@test.ru, admin@test.ru — пароль 123456")
