from dataclasses import dataclass, asdict


@dataclass
class CombinedScore:
    coverage: float
    semantic_similarity: float
    alpha: float
    score: float | None

    def to_dict(self):
        return asdict(self)


class ScoreCombiner:
    def __init__(self, alpha=0.5):
        if not 0.0 <= alpha <= 1.0:
            raise ValueError("alpha must be between 0 and 1")

        self.alpha = alpha

    def calculate(self, coverage, semantic_similarity):
        self._validate_score(coverage, "coverage")
        self._validate_score(
            semantic_similarity,
            "semantic_similarity"
        )

        score = 100 * (
            self.alpha * coverage
            + (1 - self.alpha) * semantic_similarity
        )

        return CombinedScore(
            coverage=coverage,
            semantic_similarity=semantic_similarity,
            alpha=self.alpha,
            score=score
        )

    def _validate_score(self, value, name):
        if not isinstance(value, (int, float)):
            raise TypeError(f"{name} must be a number")

        if not 0.0 <= value <= 1.0:
            raise ValueError(f"{name} must be between 0 and 1")


def combine_scores(
    coverage,
    semantic_similarity,
    alpha=0.5
):
    combiner = ScoreCombiner(alpha=alpha)

    return combiner.calculate(
        coverage=coverage,
        semantic_similarity=semantic_similarity
    ).to_dict()
