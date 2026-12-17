import argparse
import csv
import sys
from math import fsum, isfinite

from app.answer_evaluation.evaluator import Evaluator


FIELDS = {"question_id", "reference", "answer", "expert_score"}


def compare_scores(rows, evaluator, hybrid_alpha=0.3):
    if not isfinite(hybrid_alpha) or not 0 <= hybrid_alpha <= 1:
        raise ValueError("Вес покрытия должен быть от 0 до 1.")
    if evaluator.score_combiner.alpha != 1.0:
        raise ValueError("Для сравнения передайте Evaluator с оценкой по утверждениям.")
    prepared = {}
    errors = {"sbert": [], "criteria": [], "hybrid": []}
    skipped = {}
    total = 0
    for row in rows:
        total += 1
        question_id = row["question_id"].strip()
        reference = row["reference"].strip()
        if not question_id or not reference:
            raise ValueError(f"В строке {total} нет идентификатора вопроса или эталона.")
        expected = float(row["expert_score"])
        if not isfinite(expected) or not 0 <= expected <= 100:
            raise ValueError(f"Экспертный балл в строке {total} должен быть от 0 до 100.")
        previous = prepared.get(question_id)
        if previous is None:
            prepared[question_id] = evaluator.prepare(reference, question_id=question_id)
        elif prepared[question_id].text != reference:
            raise ValueError(f"Вопрос {question_id} содержит несколько эталонов под одним идентификатором.")
        result = evaluator.evaluate(prepared[question_id], row["answer"])
        if result.status != "assessed":
            skipped[result.status] = skipped.get(result.status, 0) + 1
            continue
        semantic = result.combined.semantic_similarity
        hybrid = min(100 * (hybrid_alpha * result.coverage.coverage + (1 - hybrid_alpha) * semantic),
                     result.score_limit)
        for name, score in (("sbert", 100 * semantic), ("criteria", result.score), ("hybrid", hybrid)):
            errors[name].append(abs(expected - score))
    compared = len(errors["criteria"])
    return {
        "total": total,
        "compared": compared,
        "skipped": skipped,
        "mae": {name: fsum(values) / compared if compared else None for name, values in errors.items()},
    }


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Сравнение оценок на размеченных ответах.")
    parser.add_argument("csv_path", help="CSV в UTF-8 с полями question_id, reference, answer, expert_score")
    parser.add_argument("--hybrid-alpha", type=float, default=0.3)
    args = parser.parse_args(argv)
    try:
        with open(args.csv_path, encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            if not FIELDS.issubset(reader.fieldnames or []):
                raise ValueError("В CSV отсутствуют обязательные столбцы.")
            metrics = compare_scores(reader, Evaluator(), args.hybrid_alpha)
    except (OSError, RuntimeError, TypeError, ValueError) as error:
        parser.exit(1, f"Не удалось сравнить оценки. {error}\n")
    print(f"Сравнено {metrics['compared']} из {metrics['total']} ответов.")
    for status, count in sorted(metrics["skipped"].items()):
        print(f"Исключено из сравнения ({status}): {count}")
    for name, value in metrics["mae"].items():
        error = f"{value:.2f}" if value is not None else "нет данных"
        print(f"MAE {name}: {error}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
