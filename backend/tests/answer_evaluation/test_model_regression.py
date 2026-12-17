import os
import unittest

from app.answer_evaluation.evaluator import Evaluator
from app.answer_evaluation.similarity import SemanticSimilarityService
from app.answer_evaluation.verification import InferenceService


@unittest.skipUnless(os.environ.get("GPO_RUN_MODEL_TESTS") == "1", "requires local SBERT and NLI")
class ModelRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.evaluator = Evaluator(
            similarity_service=SemanticSimilarityService(
                model_path=os.getenv("GPO_SBERT_MODEL_PATH") or None, local_files_only=True,
            ),
            inference_service=InferenceService(
                model_path=os.getenv("GPO_NLI_MODEL_PATH") or None, local_files_only=True,
            ),
        )
        cls.cycle = cls.evaluator.prepare("Цикл повторяет команды. Цикл проверяет условие.")
        cls.distance = cls.evaluator.prepare("Человек прошёл 20 метров.")

    def check_answer(self, reference, answer, score, statuses):
        result = self.evaluator.evaluate(reference, answer)
        self.assertEqual((result.score, [item.status for item in result.criteria]), (score, statuses))

    def test_changing_pronoun_to_subject_does_not_change_score(self):
        for subject in ("Он", "Цикл"):
            with self.subTest(subject=subject):
                self.check_answer(
                    self.cycle,
                    f"Цикл позволяет выполнить одну и ту же последовательность действий несколько раз. {subject} проверяет условие.",
                    100, ["confirmed", "confirmed"],
                )
                self.check_answer(self.cycle, f"Цикл повторяет команды. {subject} не проверяет условие.",
                                  50, ["confirmed", "contradicted"])

    def test_consistent_and_conflicting_what_student_said(self):
        self.check_answer(self.cycle, "Цикл не повторяет команды. Он не проверяет условие.",
                          0, ["contradicted", "contradicted"])
        self.check_answer(self.cycle, "Цикл повторяет команды. Цикл не повторяет команды.",
                          0, ["conflicting", "missing"])
        self.check_answer(self.cycle, "Цикл повторяет команды. Цикл не повторяет команды. Он проверяет условие.",
                          50, ["conflicting", "confirmed"])

    def test_units_do_not_hide_mismatches_or_negation(self):
        for answer, score, status in (
            ("Человек прошёл 0,02 километра.", 100, "confirmed"),
            ("Человек прошёл 20 километров.", 0, "contradicted"),
            ("Человек прошёл 20 секунд.", 0, "contradicted"),
            ("Человек не прошёл 0,02 километра.", 0, "contradicted"),
            ("Машина проехала 20 километров.", 0, "missing"),
        ):
            with self.subTest(answer=answer):
                self.check_answer(self.distance, answer, score, [status])

    def test_reference_order_and_scope(self):
        layers = "Нейронная сеть состоит из слоёв."
        weights = "При обучении веса связей меняются."
        self.check_answer(f"{layers} {weights}", "Нейросеть состоит из слоёв.",
                          50, ["confirmed", "missing"])
        self.check_answer(f"{weights} {layers}", "Нейросеть состоит из слоёв.",
                          50, ["missing", "confirmed"])
        self.check_answer("Код не сохраняет данные, но удаляет файл.",
                          "Код не сохраняет данные. Он удаляет файл.", 100, ["confirmed", "confirmed"])


if __name__ == "__main__":
    unittest.main()
