import unittest
from unittest.mock import Mock

from app.answer_evaluation.coverage import CoverageService
from app.answer_evaluation.coverage.criteria import build_criteria
from app.answer_evaluation.coverage.matcher import ConceptMatcher
from app.answer_evaluation.verification import InferenceResult


ENTAILMENT = InferenceResult(0.95, 0.04, 0.01)
CONTRADICTION = InferenceResult(0.01, 0.04, 0.95)
NEUTRAL = InferenceResult(0.05, 0.90, 0.05)


class MatchingTests(unittest.TestCase):
    def setUp(self):
        self.coverage = CoverageService()
        self.inference = Mock()
        self.inference.predict_many.side_effect = lambda pairs: [ENTAILMENT for _ in pairs]
        self.matcher = ConceptMatcher(self.coverage, self.inference)

    def verify(self, reference, student, similarity=0.85, tolerance=0.0):
        criteria = build_criteria(reference, self.coverage)
        fragments = self.matcher.fragments(student)
        result = self.matcher.verify(
            criteria, fragments, [[similarity] * len(fragments) for _ in criteria], tolerance,
        )
        return result

    def test_exact_match_of_other_criterion_does_not_override_paraphrase(self):
        reference = "Цикл повторяет команды. Цикл проверяет условие."
        answer = "В цикле инструкции выполняются снова. Цикл проверяет условие."

        def inference(pairs):
            return [CONTRADICTION if "проверяет" in student else ENTAILMENT for student, _ in pairs]

        self.inference.predict_many.side_effect = inference
        result = self.verify(reference, answer)
        self.assertEqual([item.status for item in result], ["confirmed", "confirmed"])
        self.assertNotIn(("Цикл проверяет условие.", "Цикл повторяет команды."),
                         self.inference.predict_many.call_args.args[0])

    def test_pronoun_negation_is_attached_to_the_correct_criterion(self):
        reference = "Цикл повторяет команды. Цикл проверяет условие."
        student = "Цикл повторяет команды. Он не проверяет условие."
        result = self.verify(reference, student)
        self.assertEqual([item.status for item in result], ["confirmed", "contradicted"])
        span = result[1].opposition
        self.assertEqual(span.text, "Он не проверяет условие.")
        self.assertEqual(student[span.start:span.end], span.text)

    def test_conflict_retains_original_support_and_opposition(self):
        result, = self.verify("Цикл повторяет команды.",
                              "Цикл повторяет команды. Цикл не повторяет команды.")
        self.assertEqual(result.status, "conflicting")
        self.assertEqual(result.support.text, "Цикл повторяет команды.")
        self.assertEqual(result.opposition.text, "Цикл не повторяет команды.")

    def test_neutral_nli_cannot_be_credited_by_reverse_direction(self):
        self.inference.predict_many.side_effect = lambda pairs: [InferenceResult(0.4, 0.59, 0.01) for _ in pairs]
        result, = self.verify("Кэш ускоряет чтение из памяти.", "Кэш ускоряет чтение.")
        self.assertNotEqual(result.status, "confirmed")
        self.inference.predict_many.assert_called_once_with([
            ("Кэш ускоряет чтение.", "Кэш ускоряет чтение из памяти."),
        ])

    def test_numeric_quantity_is_checked_together_with_negation(self):
        reference = "Человек прошёл 20 метров."
        cases = [
            ("Человек прошёл 0,02 километра.", "confirmed"),
            ("Человек прошёл 20 километров.", "contradicted"),
            ("Человек не прошёл 0,02 километра.", "contradicted"),
            ("Человек прошёл 20 секунд.", "contradicted"),
            ("Человек прошёл около 20 метров.", "uncertain"),
            ("Человек прошёл 19,9 метра.", "contradicted"),
        ]
        for answer, expected in cases:
            with self.subTest(answer=answer):
                result, = self.verify(reference, answer)
                self.assertEqual(result.status, expected)
        result, = self.verify(reference, "Человек прошёл 19,9 метра.", tolerance=0.01)
        self.assertEqual(result.status, "confirmed")

    def test_unrelated_quantity_is_not_a_contradiction(self):
        self.inference.predict_many.side_effect = lambda pairs: [NEUTRAL for _ in pairs]
        result, = self.verify("Человек прошёл 20 метров.", "Машина проехала 20 километров.")
        self.assertIsNone(result.opposition)

    def test_nli_recognizes_opposition_to_preverbal_subject(self):
        self.inference.predict_many.side_effect = lambda pairs: [CONTRADICTION for _ in pairs]
        result, = self.verify("При обучении веса связей меняются.",
                              "При обучении веса связей остаются неизменными.")
        self.assertEqual(result.status, "contradicted")

    def test_distinct_technical_entities_are_not_credited(self):
        result, = self.verify("C++ является языком программирования.",
                              "C# является языком программирования.")
        self.assertEqual(result.status, "missing")

    def test_repetition_guard_preserves_per_iteration_scope(self):
        reference = "Цикл повторяет команды."
        once, = self.verify(reference, "Цикл повторяет команды однократно.")
        per_iteration, = self.verify(reference, "Цикл выполняет команды один раз за итерацию.")
        self.assertEqual(once.status, "contradicted")
        self.assertEqual(per_iteration.status, "confirmed")

    def test_nli_batch_is_bounded_even_when_words_repeat(self):
        reference = "Цикл повторяет команды."
        student = " ".join(f"Цикл повторяет команды {word}." for word in
                           ("регулярно", "дважды", "ежедневно", "непрерывно", "периодически"))
        self.verify(reference, student)
        self.assertLessEqual(len(self.inference.predict_many.call_args.args[0]), 3)


if __name__ == "__main__":
    unittest.main()
