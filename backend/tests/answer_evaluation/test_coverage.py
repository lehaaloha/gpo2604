import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app.answer_evaluation.coverage import CoverageService
from app.answer_evaluation.coverage.tokenizer import protect_technical_terms, restore_technical_terms


class CoverageTests(unittest.TestCase):
    def setUp(self):
        with patch.dict(sys.modules, {"pymorphy3": None}):
            self.service = CoverageService()

    def test_rake_score_phrase_order(self):
        class FakeRake:
            def __init__(self, **kwargs):
                pass

            def extract_keywords_from_text(self, text):
                pass

            def get_ranked_phrases_with_scores(self):
                return [(4.0, "нейронная сеть"), (2.0, "обучение")]

        self.service.extractor = "rake"
        with patch.dict(sys.modules, {"rake_nltk": SimpleNamespace(Rake=FakeRake)}):
            concepts = self.service.extract_weighted_concepts("Эталонный ответ")
        self.assertEqual(concepts, [
            {"concept": "нейронная сеть", "weight": 1.0},
            {"concept": "обучение", "weight": 0.5},
        ])

    def test_weighted_coverage_and_explanation_agree(self):
        concepts = [
            {"concept": "нейрон", "weight": 1.0},
            {"concept": "обучение", "weight": 0.5},
        ]
        with patch.object(self.service, "extract_weighted_concepts", return_value=concepts):
            result = self.service.assess("Эталон", "нейрон")
        self.assertAlmostEqual(result.coverage, 2 / 3)
        self.assertEqual((result.matched_concepts, result.total_concepts), (1, 2))
        self.assertEqual(result.to_dict()["matches"][0]["matched"], True)

    def test_nested_concepts_are_not_counted_twice(self):
        concepts = [
            {"concept": "сеть", "weight": 1.0},
            {"concept": "нейронная сеть", "weight": 0.7},
        ]
        self.assertEqual(self.service._remove_nested_concepts_weighted(concepts), concepts[1:])

    def test_strict_threshold_requires_all_phrase_words(self):
        self.service.phrase_match_threshold = 1.0
        self.assertFalse(self.service._match_concept(["нейронный", "сеть"], ["сеть"]))
        self.assertTrue(self.service._match_concept(["нейронный", "сеть"], ["нейронный", "сеть"]))

    def test_no_concepts_returns_zero(self):
        with patch.object(self.service, "extract_weighted_concepts", return_value=[]):
            result = self.service.assess("...", "Ответ")
        self.assertEqual(result.coverage, 0.0)
        self.assertEqual(result.total_concepts, 0)

    def test_invalid_answers_are_rejected(self):
        for reference, student, error in [(None, "текст", TypeError), ("текст", " ", ValueError)]:
            with self.subTest(reference=reference, student=student):
                with self.assertRaises(error):
                    self.service.assess(reference, student)

    def test_invalid_configuration_is_rejected(self):
        for config in [
            {"top_k": 0}, {"top_k": 1.5}, {"top_k": True},
            {"extractor": "unknown"}, {"phrase_match_threshold": 0},
        ]:
            with self.subTest(config=config), self.assertRaises(ValueError):
                CoverageService(**config)

    def test_technical_terms_keep_significant_symbols(self):
        text = "C C++ C# F# .NET Node.js ASP.NET TCP/IP Wi‑Fi Python3.12 HTTP/2 UTF-8 snake_case C++17."
        self.assertEqual(self.service._tokenize(text), [
            "c", "c++", "c#", "f#", ".net", "node.js", "asp.net", "tcp/ip",
            "wi-fi", "python3.12", "http/2", "utf-8", "snake_case", "c++17",
        ])

    def test_different_languages_are_not_the_same_concept(self):
        for concept, student in [("C++", "C#"), ("C", "C++"), (".NET", "NET"), ("Node.js", "Node")]:
            with self.subTest(concept=concept, student=student):
                self.assertFalse(self.service._match_concept(
                    self.service._concept_tokens(concept), self.service._normalize(student)
                ))

    def test_technical_terms_are_distinguished_in_coverage(self):
        concepts = [{"concept": "C++", "weight": 1}, {"concept": "C#", "weight": 1}]
        with patch.object(self.service, "extract_weighted_concepts", return_value=concepts):
            result = self.service.assess("C++ и C#", "C++")
        self.assertEqual(result.coverage, 0.5)
        self.assertEqual([item["matched"] for item in result.matches], [True, False])

    def test_protection_restores_terms_without_marker_collisions(self):
        _, initial_replacements = protect_technical_terms("C++")
        existing_word = next(iter(initial_replacements))
        text = f"{existing_word} и C++ и C# и c++ и TCP/IP"
        protected, replacements = protect_technical_terms(text)
        self.assertEqual(restore_technical_terms(protected, replacements),
                         f"{existing_word} и C++ и C# и C++ и TCP/IP")
        self.assertNotIn(existing_word, replacements)

    def test_yake_receives_protected_terms_and_returns_readable_concepts(self):
        class FakeExtractor:
            def __init__(self, **kwargs):
                pass

            def extract_keywords(self, text):
                self_terms = text.split(" и ")
                return [(self_terms[0], 0.1), (self_terms[1], 0.1)]

        with patch.dict(sys.modules, {"yake": SimpleNamespace(KeywordExtractor=FakeExtractor)}):
            result = self.service.extract_weighted_concepts("C++ и C#")
        self.assertEqual([item["concept"] for item in result], ["C++", "C#"])

    def test_yake_keeps_distinct_technical_terms(self):
        try:
            import yake
        except ImportError:
            self.skipTest("yake is not installed")
        result = self.service.assess("C++ и C# и .NET и Node.js и TCP/IP.", "C#")
        self.assertEqual({concept.lower() for concept in result.concepts},
                         {"c++", "c#", ".net", "node.js", "tcp/ip"})
        self.assertEqual([item["concept"] for item in result.matches if item["matched"]], ["C#"])


if __name__ == "__main__":
    unittest.main()
