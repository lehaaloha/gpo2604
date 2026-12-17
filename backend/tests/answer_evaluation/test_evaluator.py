import contextlib
import io
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from app.answer_evaluation.cli import main
from app.answer_evaluation.benchmark import compare_scores
from app.answer_evaluation.coverage import CoverageService
from app.answer_evaluation.evaluator import Evaluator
from app.answer_evaluation.similarity import SemanticSimilarityService
from app.answer_evaluation.verification import InferenceResult


class FixedEncoder:
    def __init__(self):
        self.calls = []

    def encode(self, texts):
        self.calls.append(tuple(texts))
        return [(1.0, 0.0) for _ in texts]


class EvaluatorTests(unittest.TestCase):
    def make_evaluator(self, **options):
        self.encoder = FixedEncoder()
        inference = Mock()
        inference.model_identity.return_value = "stub-nli@v1"
        inference.predict_many.side_effect = lambda pairs: [InferenceResult(0.05, 0.9, 0.05) for _ in pairs]
        return Evaluator(
            similarity_service=SemanticSimilarityService(model=self.encoder),
            inference_service=inference, **options,
        )

    def test_full_flow_and_order_invariance_with_equal_weights(self):
        service = self.make_evaluator()
        for reference in ("Цикл повторяет команды. Цикл проверяет условие.",
                          "Цикл проверяет условие. Цикл повторяет команды."):
            result = service.evaluate(reference, "Цикл повторяет команды.")
            self.assertEqual(result.score, 50)
            self.assertEqual(result.coverage.coverage, 0.5)
            self.assertEqual(result.combined.semantic_similarity, 1)

    def test_prepared_reference_reuses_embeddings_for_multiple_answers(self):
        service = self.make_evaluator()
        reference = "Цикл повторяет команды. Цикл проверяет условие."
        prepared = service.prepare(reference, question_id="cycle")
        first = service.evaluate(prepared, "Цикл повторяет команды.")
        second = service.evaluate(prepared, "Цикл проверяет условие.")
        self.assertEqual(first.reference_revision, second.reference_revision)
        self.assertEqual(first.to_dict()["question_id"], "cycle")
        self.assertEqual(first.to_dict()["score"], 50.0)
        self.assertEqual(sum(reference in call for call in self.encoder.calls), 1)

    def test_no_yake_tag_does_not_prevent_scoring_the_fact(self):
        service = self.make_evaluator()
        with patch.object(service.coverage_service, "extract_concepts", return_value=[]):
            result = service.evaluate("Цикл повторяет команды.", "Цикл повторяет команды.")
        self.assertEqual(result.score, 100)
        self.assertEqual(result.criteria[0].criterion.tags, ())

    def test_exact_duplicate_is_not_weighted_twice(self):
        service = self.make_evaluator()
        result = service.evaluate("Цикл повторяет команды. Цикл повторяет команды. Цикл проверяет условие.",
                                  "Цикл повторяет команды.")
        self.assertEqual(result.score, 50)
        self.assertEqual(len(result.criteria), 2)

    def test_conflict_does_not_remove_credit_for_other_criteria(self):
        service = self.make_evaluator()
        result = service.evaluate(
            "Цикл повторяет команды. Цикл проверяет условие.",
            "Цикл повторяет команды. Цикл не повторяет команды. Цикл проверяет условие.",
        )
        self.assertEqual((result.status, result.score), ("assessed", 50))
        self.assertEqual([item.status for item in result.criteria], ["conflicting", "confirmed"])

    def test_uncertain_criterion_does_not_remove_credit_for_other_criteria(self):
        service = self.make_evaluator()
        service.inference_service.predict_many.side_effect = lambda pairs: [
            InferenceResult(0.4, 0.55, 0.05) for _ in pairs
        ]
        result = service.evaluate(
            "Цикл повторяет команды. Цикл проверяет условие.",
            "Цикл повторяет команды. Цикл проверяет условие перед исполнением.",
        )
        self.assertEqual((result.status, result.score), ("assessed", 50))
        self.assertEqual([item.status for item in result.criteria], ["confirmed", "uncertain"])

    def test_zero_is_returned_with_diagnostic_status_for_failures(self):
        service = self.make_evaluator(max_characters=300)
        reference = "Цикл повторяет команды."
        conflict = service.evaluate(reference, "Цикл повторяет команды. Цикл не повторяет команды.")
        self.assertEqual((conflict.status, conflict.score), ("assessed", 0))
        self.assertEqual(conflict.criteria[0].status, "conflicting")
        missing = service.evaluate(reference, "Солнце светит.")
        self.assertEqual((missing.status, missing.score), ("assessed", 0))
        no_criteria = service.evaluate("...", "Ответ")
        self.assertEqual((no_criteria.status, no_criteria.score), ("no_criteria", 0))
        invalid = service.evaluate(reference, "а" * 301)
        self.assertEqual((invalid.status, invalid.score), ("invalid_input", 0))
        with patch.object(service.similarity_service, "encode", side_effect=OSError):
            unavailable = service.evaluate(reference, "Ответ")
        self.assertEqual((unavailable.status, unavailable.score), ("unavailable", 0))

    def test_config_changed_requires_new_prepared_reference(self):
        prepared = self.make_evaluator().prepare("Цикл повторяет команды.")
        service = self.make_evaluator(semantic_threshold=0.7)
        result = service.evaluate(prepared, "Цикл повторяет команды.")
        self.assertEqual((result.status, result.score), ("stale_reference", 0))

    def test_benchmark_includes_conflicts_and_excludes_failed_evaluations(self):
        service = self.make_evaluator()
        reference = "Цикл повторяет команды."
        rows = [
            {"question_id": "cycle", "reference": reference, "answer": answer, "expert_score": score}
            for answer, score in ((reference, "100"), ("Солнце светит.", "0"),
                                  (reference + " Цикл не повторяет команды.", "0"))
        ]
        rows.append({"question_id": "no-criteria", "reference": "...", "answer": "Ответ", "expert_score": "0"})
        result = compare_scores(rows, service)
        self.assertEqual(result["compared"], 3)
        self.assertEqual(result["skipped"], {"no_criteria": 1})
        self.assertEqual(result["mae"], {"sbert": 200 / 3, "criteria": 0, "hybrid": 0})

    def test_bad_student_input_skips_models(self):
        service = self.make_evaluator()
        result = service.evaluate("Цикл повторяет команды.", "")
        self.assertEqual(result.status, "invalid_input")
        self.assertEqual(self.encoder.calls, [])

    def test_reference_limit_prevents_unbounded_keyword_extraction(self):
        service = self.make_evaluator(max_criteria=1)
        with patch.object(service.coverage_service, "extract_concepts", return_value=[]) as extract:
            result = service.evaluate("Цикл повторяет команды. Цикл проверяет условие.", "Цикл повторяет команды.")
        self.assertEqual(result.status, "invalid_input")
        self.assertEqual(extract.call_count, 1)
        self.assertEqual(self.encoder.calls, [])

    def test_default_cli_uses_yake_without_interactive_question(self):
        out = io.StringIO()
        with patch("app.answer_evaluation.cli.Evaluator", return_value=self.make_evaluator()), patch("builtins.input") as prompt:
            with contextlib.redirect_stdout(out):
                code = main(["--reference", "Цикл повторяет команды.", "--student", "Цикл повторяет команды."])
        self.assertEqual(code, 0)
        self.assertIn("Покрытие утверждений: 100.0%", out.getvalue())
        self.assertIn("Итоговая оценка: 100.00 / 100", out.getvalue())
        prompt.assert_not_called()

    def test_cli_prints_a_numeric_score_with_the_failure_reason(self):
        out = io.StringIO()
        with patch("app.answer_evaluation.cli.Evaluator", return_value=self.make_evaluator()):
            with contextlib.redirect_stdout(out):
                code = main(["--reference", "...", "--student", "Ответ"])
        self.assertEqual(code, 0)
        self.assertIn("Итоговая оценка: 0.00 / 100", out.getvalue())
        self.assertIn("В эталоне не найдено проверяемых утверждений.", out.getvalue())

    def test_rake_experiment_does_not_start_the_evaluator(self):
        with patch("app.answer_evaluation.cli.Evaluator") as factory, patch("app.answer_evaluation.cli.compare_extractors", return_value="RAKE"):
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(["--extractor", "rake"]), 0)
        factory.assert_not_called()
        with self.assertRaises(ValueError):
            Evaluator(coverage_service=CoverageService(extractor="rake"))

    def test_imports_do_not_load_models(self):
        script = ("import sys; import app.answer_evaluation.cli; "
                  "assert 'sentence_transformers' not in sys.modules; "
                  "assert 'transformers' not in sys.modules")
        result = subprocess.run(
            [sys.executable, "-B", "-c", script],
            cwd=Path(__file__).resolve().parents[2], capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "")


if __name__ == "__main__":
    unittest.main()
