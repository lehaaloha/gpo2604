from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from app.models.ai_assessment import AiAssessment
from app.models.testing import Answer, Question, QuestionBank, QuestionOption, TestingSession
from app.routers.tests import finish_test, get_result
from app.services.assessment import assess_text
from app.services.testing import finish_session


class AnswerGradingTests(TestCase):
    def setUp(self):
        self.choice = Question(id=1, bank=QuestionBank(type="single_choice", options=[
            QuestionOption(id=5, is_correct=True),
        ]))
        self.open = Question(id=2, bank=QuestionBank(
            type="text", text="Объясните устройство цикла.", reference_answer="Цикл повторяет команды.",
        ))
        self.session = TestingSession(id=1, survey_id=1, status="in_progress")
        self.answers = {
            1: Answer(selected_options=self.choice.bank.options),
            2: Answer(content="Цикл выполняет команды повторно."),
        }
        self.db = Mock()

    def finish_with(self, assessment):
        with (
            patch("app.services.testing.load_questions", return_value=[self.choice, self.open]),
            patch("app.services.testing.load_answers", return_value=self.answers),
            patch("app.services.testing.assess_text", return_value=assessment) as assess,
        ):
            finish_session(self.db, self.session)
        return assess

    def read_result(self):
        with (
            patch("app.routers.tests._get_own_session", return_value=self.session),
            patch("app.routers.tests.load_questions", return_value=[self.choice, self.open]),
            patch("app.routers.tests.load_answers", return_value=self.answers),
        ):
            return get_result(1, SimpleNamespace(id=1), self.db)

    def test_scored_zero_is_saved_and_returned_without_reference_text(self):
        assessment = AiAssessment(status="assessed", score=0, details={"private": "reference"})
        assess = self.finish_with(assessment)
        assess.assert_called_once_with(
            self.open.bank.reference_answer, self.answers[2].content, accept_reference_span=False,
        )
        self.db.commit.assert_called_once()
        self.assertIs(self.answers[2].ai_assessment, assessment)

        result = self.read_result()
        self.assertEqual((result.status, result.score, result.max_score), ("checked", 1, 1))
        self.assertEqual(result.text_assessments[0].model_dump(), {
            "question_id": 2, "question": self.open.bank.text, "status": "assessed", "score": 0,
        })

    def test_model_start_failure_gets_zero_and_finishes_attempt(self):
        with patch("app.services.assessment._evaluator", side_effect=OSError):
            with self.assertLogs("app.services.assessment", level="ERROR"):
                assessment = assess_text(self.open.bank.reference_answer, self.answers[2].content)
        self.finish_with(assessment)
        result = self.read_result()
        self.assertEqual((result.status, result.score), ("checked", 1))
        self.assertEqual(result.text_assessments[0].status, "unavailable")
        self.assertEqual(result.text_assessments[0].score, 0)

    def test_missing_reference_gets_zero_with_diagnostic_status(self):
        self.open.bank.reference_answer = None
        with patch("app.services.assessment._evaluator") as evaluator:
            assessment = assess_text(self.open.bank.reference_answer, self.answers[2].content)
        evaluator.assert_not_called()
        self.finish_with(assessment)
        result = self.read_result()
        self.assertEqual(result.status, "checked")
        self.assertEqual((result.text_assessments[0].status, result.text_assessments[0].score),
                         ("missing_reference", 0))

    def test_unanswered_text_does_not_call_the_evaluator(self):
        del self.answers[2]
        self.finish_with(None).assert_not_called()
        result = self.read_result().text_assessments[0]
        self.assertEqual((result.status, result.score), ("unanswered", 0))

    def test_existing_result_with_null_score_is_returned_as_zero(self):
        self.session.status = "in_review"
        self.session.score = self.session.max_score = 0
        self.answers[2].ai_assessment = AiAssessment(status="needs_review", score=None)
        result = self.read_result().text_assessments[0]
        self.assertEqual((result.status, result.score), ("needs_review", 0))

    def test_sberquad_question_uses_its_own_reference_span(self):
        self.open.bank.sberquad_id = 17
        self.open.bank.reference_answer = "Скорость света"
        assess = self.finish_with(AiAssessment(status="assessed", score=100))
        assess.assert_called_once_with("Скорость света", self.answers[2].content, accept_reference_span=True)

    def test_finish_can_be_retried_without_recomputing_assessments(self):
        self.session.status = "checked"
        with (
            patch("app.routers.tests._get_own_session", return_value=self.session),
            patch("app.routers.tests.finish_session") as finish,
        ):
            self.assertEqual(finish_test(1, SimpleNamespace(id=1), self.db).status, "checked")
        finish.assert_not_called()
