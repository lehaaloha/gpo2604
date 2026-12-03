import json
from dataclasses import asdict, dataclass
from hashlib import sha256
from math import fsum, isfinite

from app.answer_evaluation.coverage import CoverageResult, CoverageService
from app.answer_evaluation.coverage.criteria import Criterion, build_criteria
from app.answer_evaluation.coverage.matcher import ConceptMatcher, CriterionResult
from app.answer_evaluation.errors import InputLimitError
from app.answer_evaluation.scoring import CombinedScore, ScoreCombiner
from app.answer_evaluation.similarity import SemanticSimilarityService
from app.answer_evaluation.verification import InferenceService


RULES_VERSION = "criteria-v1"


def fingerprint(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class PreparedReference:
    text: str
    criteria: tuple[Criterion, ...]
    reference_vector: tuple[float, ...]
    criterion_vectors: tuple[tuple[float, ...], ...]
    revision: str
    configuration: str
    question_id: str | None
    relative_tolerance: float


@dataclass
class EvaluationResult:
    coverage: CoverageResult
    combined: CombinedScore
    base_score: float | None = None
    score_limit: float = 100.0
    contradiction_ratio: float = 0.0
    status: str = "assessed"
    criteria: tuple[CriterionResult, ...] = ()
    reference_revision: str | None = None
    question_id: str | None = None
    rules_version: str = RULES_VERSION
    configuration: str | None = None
    models: tuple[str, str] = ("", "")
    reason: str | None = None

    @property
    def score(self) -> float | None:
        return self.combined.score

    def to_dict(self) -> dict:
        return asdict(self) | {"score": self.score}


class Evaluator:
    def __init__(
        self,
        coverage_service: CoverageService | None = None,
        similarity_service: SemanticSimilarityService | None = None,
        score_combiner: ScoreCombiner | None = None,
        inference_service: InferenceService | None = None,
        semantic_threshold: float = 0.55,
        entailment_threshold: float = 0.6,
        contradiction_threshold: float = 0.6,
        *,
        max_candidates: int = 3,
        max_characters: int = 4000,
        max_criteria: int = 24,
        max_fragments: int = 48,
    ):
        self.coverage_service = coverage_service if coverage_service is not None else CoverageService()
        if self.coverage_service.extractor != "yake":
            raise ValueError("Для оценивания предусмотрен YAKE. RAKE доступен для сравнения извлечения.")
        self.similarity_service = similarity_service if similarity_service is not None else SemanticSimilarityService()
        self.inference_service = inference_service if inference_service is not None else InferenceService()
        self.score_combiner = score_combiner if score_combiner is not None else ScoreCombiner(alpha=1.0)
        self.matcher = ConceptMatcher(
            self.coverage_service, self.inference_service, semantic_threshold=semantic_threshold,
            entailment_threshold=entailment_threshold, contradiction_threshold=contradiction_threshold,
            max_candidates=max_candidates,
        )
        for value in (max_characters, max_criteria, max_fragments):
            if not isinstance(value, int) or isinstance(value, bool) or value < 1:
                raise ValueError("Лимиты должны быть положительными целыми числами.")
        self.max_characters = max_characters
        self.max_criteria = max_criteria
        self.max_fragments = max_fragments
        self.models = (self.similarity_service.model_identity(), self.inference_service.model_identity())
        self.configuration = fingerprint((
            RULES_VERSION, self.models, self.score_combiner.alpha, self.coverage_service.top_k,
            semantic_threshold, entailment_threshold, contradiction_threshold, max_candidates,
            max_characters, max_criteria, max_fragments,
        ))[:16]

    def warmup(self):
        self.similarity_service.warmup()
        self.inference_service.warmup()

    def prepare(self, reference: str, *, question_id: str | None = None,
                relative_tolerance: float = 0.0) -> PreparedReference:
        self._validate_text(reference, "Эталон")
        if (isinstance(relative_tolerance, bool) or not isinstance(relative_tolerance, (int, float))
                or not isfinite(relative_tolerance) or not 0 <= relative_tolerance < 1):
            raise ValueError("Допустимая относительная погрешность должна быть от 0 до 1, не включая 1.")
        criteria = build_criteria(reference, self.coverage_service, max_criteria=self.max_criteria)
        vectors = self._encode([reference, *(criterion.text for criterion in criteria)]) if criteria else [()]
        revision = fingerprint((reference, [asdict(item) for item in criteria], relative_tolerance))[:16]
        return PreparedReference(
            reference, criteria, vectors[0], tuple(vectors[1:]), revision,
            self.configuration, question_id, float(relative_tolerance),
        )

    def evaluate(self, reference: str | PreparedReference, student: str) -> EvaluationResult:
        prepared = reference if isinstance(reference, PreparedReference) else None
        try:
            self._validate_text(student, "Ответ")
            fragments = self.matcher.fragments(student)
            if len(fragments) > self.max_fragments:
                raise InputLimitError("В ответе слишком много фрагментов.")
            if prepared is None:
                prepared = self.prepare(reference)
            elif prepared.configuration != self.configuration:
                return self._failure("stale_reference", "Подготовьте эталон заново с текущими настройками.", prepared)
            if not prepared.criteria:
                return self._failure("no_criteria", "В эталоне не найдено проверяемых утверждений.", prepared)
            vectors = self._encode([student, *(fragment.text for fragment in fragments)])
            similarity = self.similarity_service.compare_embeddings([prepared.reference_vector], vectors[:1])[0][0]
            scores = self.similarity_service.compare_embeddings(prepared.criterion_vectors, vectors[1:])
            results = self.matcher.verify(prepared.criteria, fragments, scores, prepared.relative_tolerance)
        except InputLimitError as error:
            return self._failure("invalid_input", str(error), prepared)
        except (ImportError, OSError, RuntimeError, TypeError, ValueError):
            return self._failure("unavailable", "Модель оценки недоступна.", prepared)
        return self._score(prepared, results, similarity)

    def _encode(self, texts):
        unique = list(dict.fromkeys(texts))
        vectors = dict(zip(unique, self.similarity_service.encode(unique), strict=True))
        return [tuple(vectors[text]) for text in texts]

    def _validate_text(self, text, label):
        if not isinstance(text, str) or not text.strip():
            raise InputLimitError(f"{label} должен быть непустым текстом.")
        if len(text) > self.max_characters:
            raise InputLimitError(f"{label} превышает лимит в {self.max_characters} символов.")

    def _metadata(self, prepared):
        return {
            "reference_revision": prepared.revision if prepared else None,
            "question_id": prepared.question_id if prepared else None,
            "configuration": self.configuration,
            "models": self.models,
        }

    def _failure(self, status, reason, prepared):
        return EvaluationResult(
            CoverageResult(0.0, 0, 0, [], []), CombinedScore(0.0, 0.0, self.score_combiner.alpha, None),
            status=status, reason=reason, **self._metadata(prepared),
        )

    def _score(self, prepared, results, similarity):
        total = fsum(result.criterion.weight for result in results)
        confirmed = [result for result in results if result.status == "confirmed"]
        coverage = fsum(result.criterion.weight for result in confirmed) / total
        opposing = fsum(result.criterion.weight for result in results
                         if result.status in {"contradicted", "conflicting"}) / total
        table = []
        for result in results:
            evidence = result.support or result.opposition or result.candidate
            table.append({
                "concept": result.criterion.text,
                "weight": result.criterion.weight,
                "matched": result.status == "confirmed",
                "status": result.status,
                "reference_fragment": result.criterion.source,
                "student_fragment": evidence.text if evidence else "",
            })
        combined = self.score_combiner.calculate(coverage, similarity)
        base = combined.score
        limit = 100 * (1 - opposing) if confirmed else 0.0
        review = any(result.status in {"uncertain", "conflicting"} for result in results)
        combined.score = None if review else min(base, limit)
        return EvaluationResult(
            CoverageResult(coverage, len(confirmed), len(results), [item["concept"] for item in table], table),
            combined, base, limit, opposing, "needs_review" if review else "assessed", results,
            **self._metadata(prepared),
        )
