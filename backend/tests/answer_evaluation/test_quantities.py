import unittest

from app.answer_evaluation.coverage.quantities import compare_quantities


class QuantityTests(unittest.TestCase):
    def test_equivalent_distance_leaves_negation_for_nli(self):
        result = compare_quantities(
            "Человек прошёл 20 метров.", "Человек не прошёл 0,02 километра."
        )
        self.assertEqual(result.status, "equal")
        self.assertEqual(result.reference, "Человек прошёл 20 м.")
        self.assertEqual(result.student, "Человек не прошёл 20 м.")

    def test_wrong_distance_and_incompatible_unit_remain_mismatches(self):
        for text, status in (("20 километров", "different"), ("20 секунд", "incompatible")):
            with self.subTest(text=text):
                result = compare_quantities("Путь составил 20 м.", f"Путь составил {text}.")
                self.assertEqual(result.status, status)
                self.assertEqual(result.reference, result.student)

    def test_equivalent_units_convert_without_float_approximations(self):
        examples = (
            ("1 000 граммов", "1 кг"),
            ("36 километров в час", "10 м / с"),
            ("20 °C", "68 градусов по Фаренгейту"),
            ("−40 °C", "-40 °F"),
            ("2 часа", "120 минут"),
        )
        for reference, student in examples:
            with self.subTest(reference=reference):
                result = compare_quantities(reference, student)
                self.assertEqual(result.status, "equal")
                self.assertEqual(result.reference, result.student)

    def test_rounding_tolerance_must_be_explicit(self):
        self.assertEqual(compare_quantities("20 м", "20,2 м").status, "different")
        self.assertEqual(compare_quantities("20 м", "20,2 м", 0.01).status, "equal")
        self.assertEqual(compare_quantities("0 м", "1 м", 0.1).status, "different")
        with self.assertRaises(ValueError):
            compare_quantities("20 м", "20,2 м", float("nan"))

    def test_candidate_with_missing_quantity_is_not_confirmed(self):
        result = compare_quantities("Лифт поднялся на 20 м.", "Лифт поднялся.")
        self.assertEqual(result.status, "missing")

    def test_ambiguous_quantities_do_not_turn_into_constants(self):
        for reference in ("около 20 м", "от 10 до 20 метров", "10–20 м", "1/2 км",
                          "20 м²", "Воздух нагрелся на 20 °C"):
            with self.subTest(reference=reference):
                result = compare_quantities(reference, "20 м")
                self.assertEqual(result.status, "ambiguous")
                self.assertEqual(result.reference, reference)

    def test_multiple_quantities_require_a_clear_alignment(self):
        reference = "Ширина 2 м и высота 3 м."
        self.assertEqual(compare_quantities(reference, "Ширина 200 см и высота 300 см.").status, "equal")
        self.assertEqual(compare_quantities(reference, "Ширина 3 м и высота 2 м.").status, "different")
        self.assertEqual(compare_quantities(reference, "Высота 3 м и ширина 2 м.").status, "ambiguous")

    def test_only_quantity_spans_are_hidden_from_token_checks(self):
        reference = "Python 3.12 и C++ измеряют 20 м."
        student = "Python 3.11 и C# измеряют 0,02 км."
        result = compare_quantities(reference, student)
        self.assertEqual(result.status, "equal")
        self.assertNotIn("20 м", result.reference_without_quantities)
        self.assertNotIn("0,02 км", result.student_without_quantities)
        self.assertIn("Python 3.12 и C++", result.reference_without_quantities)
        self.assertIn("Python 3.11 и C#", result.student_without_quantities)

    def test_non_quantity_text_passes_through_unchanged(self):
        reference = "Python 3.12 in production."
        student = "Python 3.11 in production."
        result = compare_quantities(reference, student)
        self.assertEqual(result.status, "none")
        self.assertEqual((result.reference, result.student), (reference, student))
        self.assertEqual((result.reference_without_quantities, result.student_without_quantities),
                         (reference, student))


if __name__ == "__main__":
    unittest.main()
