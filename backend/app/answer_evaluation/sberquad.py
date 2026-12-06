import argparse
from dataclasses import dataclass
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

import pandas as pd
from huggingface_hub import hf_hub_download


DATASET_ID = "kuznetsoffandrey/sberquad"
SPLITS = ("train", "validation", "test")
COLUMNS = ["question", "context"]
TEST_SIZE = 5


@dataclass(frozen=True)
class SberQuADQuestion:
    id: int
    question: str
    context: str
    reference: str


def load_sberquad(split: str = "train", *, with_references: bool = False) -> pd.DataFrame:
    """Загрузить вопросы и контексты из одной выборки SberQuAD."""
    if split not in SPLITS:
        raise ValueError(f"Неизвестная выборка {split!r}. Доступны: {', '.join(SPLITS)}.")

    path = hf_hub_download(
        repo_id=DATASET_ID,
        repo_type="dataset",
        filename=f"sberquad/{split}-00000-of-00001.parquet",
    )
    columns = [*COLUMNS, "id", "answers"] if with_references else COLUMNS
    return pd.read_parquet(path, engine="pyarrow", columns=columns)


def sample_sberquad_questions() -> list[SberQuADQuestion]:
    """Выбрать пять вопросов с разными контекстами и проверяемыми эталонами из train."""
    frame = load_sberquad(with_references=True).sort_values("id")
    rows = list(frame.itertuples(index=False))
    Random(42).shuffle(rows)

    selected = []
    for row in rows:
        if not isinstance(row.question, str) or not isinstance(row.context, str) or not isinstance(row.answers, dict):
            continue
        question, context = row.question.strip(), row.context.strip()
        if not question or not context or any(q.question == question or q.context == context for q in selected):
            continue

        texts, offsets = row.answers.get("text"), row.answers.get("answer_start")
        # В train каждому вопросу соответствует один размеченный ответ.
        if texts is None or offsets is None or len(texts) != 1 or len(offsets) != 1:
            continue
        reference, offset = texts[0], offsets[0]
        if not isinstance(reference, str) or not reference.strip() or offset is None or offset < 0:
            continue
        if row.context[offset:offset + len(reference)] != reference:
            continue

        selected.append(SberQuADQuestion(int(row.id), question, context, reference.strip()))
        if len(selected) == TEST_SIZE:
            return selected

    raise ValueError(f"В SberQuAD не найдено {TEST_SIZE} вопросов с разными контекстами и валидными эталонами")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Сохранить вопросы и контексты SberQuAD в Parquet.")
    parser.add_argument("output", type=Path, help="Путь к выходному файлу")
    parser.add_argument("--split", choices=SPLITS, default="train", help="Выборка (по умолчанию train)")
    args = parser.parse_args(argv)

    rows = load_sberquad(args.split)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.output.parent) as temp_dir:
        temp_path = Path(temp_dir) / "sberquad.parquet"
        rows.to_parquet(temp_path, engine="pyarrow", index=False)
        temp_path.replace(args.output)
    print(f"Сохранено строк: {len(rows)}. Файл: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
