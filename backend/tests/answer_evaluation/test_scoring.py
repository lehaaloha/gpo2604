import unittest

from app.answer_evaluation.scoring import ScoreCombiner, combine_scores


class ScoringTests(unittest.TestCase):
    def test_weighted_score_and_boundary_weights(self):
        self.assertAlmostEqual(combine_scores(0.5, 0.8, alpha=0.3)["score"], 71.0)
        self.assertEqual(ScoreCombiner(alpha=1).calculate(0.5, 0.8).score, 50)
        self.assertEqual(ScoreCombiner(alpha=0).calculate(0.5, 0.8).score, 80)

    def test_invalid_scores_are_rejected(self):
        for value in [-0.1, 1.1, float("nan"), float("inf")]:
            for args in [(value, 0.5), (0.5, value)]:
                with self.subTest(args=args), self.assertRaises(ValueError):
                    ScoreCombiner().calculate(*args)
        with self.assertRaises(TypeError):
            ScoreCombiner().calculate("0.5", 0.5)

    def test_invalid_weights_are_rejected(self):
        for alpha in [-0.1, 1.1, float("nan")]:
            with self.subTest(alpha=alpha), self.assertRaises(ValueError):
                ScoreCombiner(alpha=alpha)


if __name__ == "__main__":
    unittest.main()
