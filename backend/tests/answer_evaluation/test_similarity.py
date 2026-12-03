import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from app.answer_evaluation.similarity import SemanticSimilarityService


class SimilarityTests(unittest.TestCase):
    def test_cosine_values_and_negative_policy(self):
        for vectors, expected in [
            ([[1, 0], [1, 0]], 1.0),
            ([[1, 0], [0, 1]], 0.0),
            ([[1, 0], [-1, 0]], 0.0),
            ([[1, 0], [3, 4]], 0.6),
        ]:
            with self.subTest(vectors=vectors):
                encoder = Mock()
                encoder.encode.return_value = vectors
                service = SemanticSimilarityService(model=encoder)
                self.assertAlmostEqual(service.calculate("Эталон", "Ответ"), expected)
                encoder.encode.assert_called_once_with(["Эталон", "Ответ"])

    def test_model_is_loaded_on_first_calculation_and_reused(self):
        encoder = Mock()
        encoder.encode.return_value = [[1, 0], [1, 0]]
        factory = Mock(return_value=encoder)
        with patch.dict(sys.modules, {"sentence_transformers": SimpleNamespace(SentenceTransformer=factory)}):
            service = SemanticSimilarityService(model_name="test-model")
            factory.assert_not_called()
            service.calculate("Эталон", "Ответ")
            service.calculate("Другой эталон", "Другой ответ")
        factory.assert_called_once_with("test-model")

    def test_invalid_vectors_are_rejected(self):
        for vectors in [
            [[0, 0], [1, 0]], [[1], [1, 0]], [[], []],
            [[float("nan")], [1]], [[float("inf")], [1]], [[1]],
        ]:
            with self.subTest(vectors=vectors):
                encoder = Mock()
                encoder.encode.return_value = vectors
                with self.assertRaises(ValueError):
                    SemanticSimilarityService(model=encoder).calculate("Эталон", "Ответ")

    def test_invalid_answers_do_not_call_encoder(self):
        encoder = Mock()
        service = SemanticSimilarityService(model=encoder)
        for reference, student, error in [(None, "Ответ", TypeError), ("Эталон", " ", ValueError)]:
            with self.subTest(reference=reference), self.assertRaises(error):
                service.calculate(reference, student)
        encoder.encode.assert_not_called()

    def test_comparison_matrix_batches_and_deduplicates_texts(self):
        encoder = Mock()
        encoder.encode.return_value = [[1, 0], [0, 1], [3, 4]]
        service = SemanticSimilarityService(model=encoder)
        result = service.compare_many(["A", "B", "A"], ["C", "A"])
        encoder.encode.assert_called_once_with(["A", "B", "C"])
        self.assertEqual(len(result), 3)
        self.assertAlmostEqual(result[0][0], 0.6)
        self.assertAlmostEqual(result[1][0], 0.8)
        self.assertEqual(result[0][1], 1)
        self.assertEqual(result[0], result[2])

    def test_prepared_embeddings_are_reused_without_reencoding_the_reference(self):
        encoder = Mock()
        encoder.encode.side_effect = [[[3, 4]], [[1, 0]], [[0, 1]]]
        service = SemanticSimilarityService(model=encoder)
        reference = service.encode(["Эталон"])
        first = service.compare_embeddings(reference, service.encode(["Ответ 1"]))
        second = service.compare_embeddings(reference, service.encode(["Ответ 2"]))
        self.assertAlmostEqual(first[0][0], 0.6)
        self.assertAlmostEqual(second[0][0], 0.8)
        self.assertEqual(encoder.encode.call_count, 3)

    def test_long_text_is_rejected_before_encoding(self):
        tokenize = Mock(return_value={"input_ids": [[1, 2, 3, 4, 5]]})
        encode = Mock()
        model = SimpleNamespace(encode=encode, tokenizer=tokenize, max_seq_length=4)
        service = SemanticSimilarityService(model=model)
        with self.assertRaisesRegex(ValueError, "4 токенов"):
            service.encode(["Длинный ответ"])
        self.assertFalse(tokenize.call_args.kwargs["truncation"])
        encode.assert_not_called()

    def test_explicit_local_model_path_defaults_to_offline_loading(self):
        encoder = Mock()
        encoder.encode.return_value = [[1, 0]]
        factory = Mock(return_value=encoder)
        path = Path(__file__).parent.resolve()
        with patch.dict(sys.modules, {"sentence_transformers": SimpleNamespace(SentenceTransformer=factory)}):
            service = SemanticSimilarityService(model_path=path, device="cpu")
            service.warmup()
        factory.assert_called_once_with(str(path), device="cpu", local_files_only=True)


if __name__ == "__main__":
    unittest.main()
