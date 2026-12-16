from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import pandas as pd

from app.answer_evaluation.sberquad import TEST_SIZE, load_it_sberquad_questions, sample_sberquad_questions
from app.services.assessment import assess_text


class SberQuADTests(TestCase):
    def test_selects_five_stable_questions_with_their_annotated_answers(self):
        rows = []
        for row_id in range(8):
            answer = f"Ответ {row_id}"
            context = f"Отрывок содержит «{answer}»."
            rows.append({
                "id": row_id, "question": f"Вопрос {row_id}?", "context": context,
                "answers": {"text": [answer], "answer_start": [context.index(answer)]},
            })
        rows[1]["answers"]["answer_start"] = [0]
        rows[6]["context"] = rows[0]["context"]
        rows[6]["answers"] = rows[0]["answers"]
        frame = pd.DataFrame(rows)
        with (
            patch("app.answer_evaluation.sberquad.IT_QUESTION_IDS", frozenset(range(7))),
            patch("app.answer_evaluation.sberquad.load_sberquad", return_value=frame) as load,
        ):
            sample = sample_sberquad_questions()
            load.assert_called_once_with(with_references=True)
            load.return_value = frame.iloc[::-1]
            self.assertEqual(sample_sberquad_questions(), sample)
            self.assertEqual({q.id for q in load_it_sberquad_questions()}, {0, 2, 3, 4, 5})

        self.assertEqual(len(sample), TEST_SIZE)
        self.assertEqual(len({question.context for question in sample}), TEST_SIZE)
        self.assertNotIn(1, {question.id for question in sample})
        for question in sample:
            row = rows[question.id]
            self.assertEqual(question.question, row["question"])
            self.assertEqual(question.reference, row["answers"]["text"][0])

    def test_exact_short_dataset_answer_is_accepted(self):
        with patch("app.services.assessment._evaluator") as evaluator:
            assessment = assess_text("в Лондоне", "В   Лондоне.", accept_reference_span=True)

        self.assertEqual((assessment.status, assessment.score), ("assessed", 100.0))
        evaluator.assert_not_called()

    def test_answer_with_negation_uses_semantic_evaluation(self):
        result = SimpleNamespace(status="assessed", score=0.0, to_dict=lambda: {"score": 0.0})
        with patch("app.services.assessment._evaluator") as evaluator:
            evaluator.return_value.evaluate.return_value = result
            assessment = assess_text("в Лондоне", "Не в Лондоне.", accept_reference_span=True)

        evaluator.return_value.evaluate.assert_called_once_with("в Лондоне", "Не в Лондоне.")
        self.assertEqual(assessment.score, 0.0)
