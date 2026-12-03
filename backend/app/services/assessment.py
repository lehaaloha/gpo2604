import logging
import os
from functools import lru_cache
from threading import Lock

from app.answer_evaluation.evaluator import Evaluator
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


def assess_text(reference: str | None, answer: str) -> AiAssessment:
    if not reference or not reference.strip():
        return AiAssessment(status="missing_reference")

    try:
        with _evaluation_lock:
            result = _evaluator().evaluate(reference, answer)
    except (ImportError, OSError, RuntimeError, TypeError, ValueError):
        logger.exception("Не удалось запустить проверку открытого ответа")
        return AiAssessment(status="unavailable")

    if result.status == "unavailable":
        logger.warning("Модель проверки открытых ответов недоступна")
    return AiAssessment(status=result.status, score=result.score, details=result.to_dict())
