import argparse
import os
import sys

from app.answer_evaluation.coverage import CoverageService
from app.answer_evaluation.evaluator import EvaluationResult, Evaluator
from app.answer_evaluation.scoring import ScoreCombiner
from app.answer_evaluation.similarity import DEFAULT_MODEL, SemanticSimilarityService
from app.answer_evaluation.verification import DEFAULT_NLI_MODEL, InferenceService


reference_answer = (
    "Сервис хранит запись в кэше 120 секунд. По истечении этого срока сервис удаляет запись из кэша. "
    "При ошибке базы данных сервис записывает причину в журнал. "
    "При ошибке базы данных сервис не отправляет уведомление пользователю."
)
student_answer = (
    "Сервис держит запись в кэше 2 минуты и удаляет её после истечения срока. "
    "Если база данных выдаёт ошибку, сервис не записывает причину в журнал."
)


def format_result(result: EvaluationResult) -> str:
    if result.reason:
        return f"Оценка не рассчитана. {result.reason}"
    assessment = f"{result.score:.2f} / 100" if result.score is not None else "требуется проверка"
    lines = [
        f"Покрытие утверждений: {result.coverage.coverage:.1%}",
        f"Семантическое сходство: {result.combined.semantic_similarity:.1%}",
        f"Итоговая оценка: {assessment}",
        "",
    ]
    statuses = {
        "confirmed": "подтверждено", "contradicted": "противоречие",
        "conflicting": "есть подтверждение и противоречие",
        "uncertain": "неоднозначно", "missing": "не найдено",
    }
    if result.criteria:
        width = max(len("Утверждение"), *(len(item.criterion.text) for item in result.criteria))
        lines.append(f"{'Утверждение':<{width}} | {'Вес':>5} | Результат")
        for item in result.criteria:
            lines.append(f"{item.criterion.text:<{width}} | {item.criterion.weight:5.2f} | {statuses[item.status]}")
    return "\n".join(lines)


def compare_extractors(reference, top_k):
    results = []
    for method in ("yake", "rake"):
        service = CoverageService(extractor=method, top_k=top_k)
        try:
            terms = service.extract_concepts(reference)
        except ModuleNotFoundError as error:
            if method != "rake" or error.name != "rake_nltk":
                raise
            results.append("RAKE доступен после отдельной установки rake-nltk.")
        else:
            results.append(f"{method.upper()}: {', '.join(terms) or 'нет ключевых фраз'}")
    return "\n".join(results)


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Проверка открытого ответа.")
    parser.add_argument("--reference", default=reference_answer, help="Эталонный ответ")
    parser.add_argument("--student", default=student_answer, help="Ответ студента")
    parser.add_argument("--extractor", choices=("yake", "rake"), default="yake", help=argparse.SUPPRESS)
    parser.add_argument("--compare-extractors", action="store_true", help="Сравнить ключевые фразы YAKE и RAKE")
    parser.add_argument("--top-k", type=int, default=10, help="Лимит ключевых фраз на утверждение")
    parser.add_argument("--alpha", type=float, default=1.0, help="Вес покрытия в формуле для экспериментов")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--nli-model", default=DEFAULT_NLI_MODEL)
    parser.add_argument("--model-path")
    parser.add_argument("--nli-model-path")
    parser.add_argument("--device")
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--semantic-threshold", type=float, default=0.55)
    parser.add_argument("--entailment-threshold", type=float, default=0.6)
    parser.add_argument("--contradiction-threshold", type=float, default=0.6)
    parser.add_argument("--relative-tolerance", type=float, default=0.0, help="Допуск для величин, например 0.01 для 1%")
    args = parser.parse_args(argv)
    os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
    try:
        if args.compare_extractors or args.extractor == "rake":
            print(compare_extractors(args.reference, args.top_k))
            return 0
        evaluator = Evaluator(
            coverage_service=CoverageService(top_k=args.top_k),
            score_combiner=ScoreCombiner(alpha=args.alpha),
            similarity_service=SemanticSimilarityService(
                model_name=args.model, model_path=args.model_path,
                device=args.device, local_files_only=True if args.offline else None,
            ),
            inference_service=InferenceService(
                model_name=args.nli_model, model_path=args.nli_model_path,
                device=args.device, local_files_only=True if args.offline else None,
            ),
            semantic_threshold=args.semantic_threshold,
            entailment_threshold=args.entailment_threshold,
            contradiction_threshold=args.contradiction_threshold,
        )
        reference = args.reference
        if args.relative_tolerance:
            reference = evaluator.prepare(reference, relative_tolerance=args.relative_tolerance)
        result = evaluator.evaluate(reference, args.student)
    except (TypeError, ValueError) as error:
        parser.error(str(error))
    except (OSError, RuntimeError) as error:
        parser.exit(1, f"Не удалось выполнить расчёт. {error}\n")
    print(format_result(result))
    return {"invalid_input": 2, "unavailable": 1}.get(result.status, 0)


if __name__ == "__main__":
    raise SystemExit(main())
