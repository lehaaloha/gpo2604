import logging
import os
from functools import lru_cache
from threading import Lock

from app.answer_evaluation.coverage.criteria import literal_key
from app.answer_evaluation.evaluator import Evaluator, RULES_VERSION
from app.answer_evaluation.similarity import SemanticSimilarityService
from app.answer_evaluation.verification import InferenceService
from app.models.ai_assessment import AiAssessment


logger = logging.getLogger(__name__)
_evaluation_lock = Lock()


@lru_cache(maxsize=1)
def _evaluator() -> Evaluator:
    return Evaluator(
        similarity_service=SemanticSimilarityService(model_path=os.getenv("GPO_SBERT_MODEL_PATH") or None),
        inference_service=InferenceService(model_path=os.getenv("GPO_NLI_MODEL_PATH") or None),
    )


def assess_text(reference: str | None, answer: str, *, accept_reference_span: bool = False) -> AiAssessment:
    if not reference or not reference.strip():
        return AiAssessment(status="missing_reference", score=0.0)

    if accept_reference_span:
        reference_key = literal_key(reference)
        if reference_key and reference_key == literal_key(answer):
            return AiAssessment(
                status="assessed", score=100.0,
                details={"method": "sberquad_reference_match", "rules_version": RULES_VERSION},
            )

    try:
        with _evaluation_lock:
            result = _evaluator().evaluate(reference, answer)
    except (ImportError, OSError, RuntimeError, TypeError, ValueError):
        logger.exception("Не удалось запустить проверку открытого ответа")
        return AiAssessment(status="unavailable", score=0.0)

    if result.status == "unavailable":
        logger.warning("Модель проверки открытых ответов недоступна")
    return AiAssessment(status=result.status, score=result.score, details=result.to_dict())
