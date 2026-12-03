import contextlib
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from app.answer_evaluation.verification import InferenceResult, InferenceService


class VerificationTests(unittest.TestCase):
    def make_service(self, sequence_length=32):
        service = InferenceService()
        service._model = Mock()
        service._model.config = SimpleNamespace(
            id2label={0: "contradiction", 1: "entailment", 2: "neutral"}, max_position_embeddings=512
        )
        service._tokenizer = Mock(return_value={"input_ids": SimpleNamespace(shape=(1, sequence_length))})
        logits = SimpleNamespace(softmax=lambda dim: SimpleNamespace(tolist=lambda: [[0.1, 0.8, 0.1]]))
        service._model.return_value = SimpleNamespace(logits=logits)
        return service

    def test_probabilities_use_labels_from_model_config(self):
        service = self.make_service()
        with patch.dict(sys.modules, {"torch": SimpleNamespace(inference_mode=contextlib.nullcontext)}):
            result = service.predict_many([("Ответ", "Эталон")])[0]
        self.assertEqual(result, InferenceResult(entailment=0.8, neutral=0.1, contradiction=0.1))

    def test_repeated_pairs_are_deduplicated_only_within_a_request(self):
        service = self.make_service()
        pair = ("Ответ", "Эталон")
        with patch.dict(sys.modules, {"torch": SimpleNamespace(inference_mode=contextlib.nullcontext)}):
            first = service.predict_many([pair, pair])
            service._model.assert_called_once()
            second = service.predict_many([pair])
        self.assertEqual(service._model.call_count, 2)
        self.assertEqual(first, [second[0], second[0]])

    def test_long_input_is_rejected_without_silent_truncation(self):
        service = self.make_service(sequence_length=513)
        with patch.dict(sys.modules, {"torch": SimpleNamespace(inference_mode=contextlib.nullcontext)}):
            with self.assertRaisesRegex(ValueError, "слишком длинный"):
                service.predict_many([("Ответ", "Эталон")])
        service._model.assert_not_called()

    def test_configured_limit_is_applied_below_model_capacity(self):
        service = self.make_service(sequence_length=32)
        service.max_tokens = 20
        with patch.dict(sys.modules, {"torch": SimpleNamespace(inference_mode=contextlib.nullcontext)}):
            with self.assertRaisesRegex(ValueError, "20 токенов"):
                service.predict_many([("Ответ", "Эталон")])
        service._model.assert_not_called()

    def test_invalid_inputs_do_not_load_model(self):
        service = InferenceService()
        with patch.object(service, "_load") as loader:
            for pair, error in [(("", "текст"), ValueError), ((None, "текст"), TypeError)]:
                with self.subTest(pair=pair), self.assertRaises(error):
                    service.predict_many([pair])
            self.assertEqual(service.predict_many([]), [])
        loader.assert_not_called()

    def test_invalid_probabilities_are_rejected(self):
        for values in [(float("nan"), 0, 1), (-0.1, 0.1, 1), (0.5, 0.5, 0.5)]:
            with self.subTest(values=values), self.assertRaises(ValueError):
                InferenceResult(*values)


if __name__ == "__main__":
    unittest.main()
