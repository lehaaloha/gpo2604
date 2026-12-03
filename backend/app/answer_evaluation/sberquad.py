import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd
from huggingface_hub import hf_hub_download


DATASET_ID = "kuznetsoffandrey/sberquad"
SPLITS = ("train", "validation", "test")
COLUMNS = ["question", "context"]


def load_sberquad(split: str = "train") -> pd.DataFrame:
    """Загрузить вопросы и контексты из одной выборки SberQuAD."""
    if split not in SPLITS:
        raise ValueError(f"Неизвестная выборка {split!r}. Доступны: {', '.join(SPLITS)}.")

    path = hf_hub_download(
        repo_id=DATASET_ID,
        repo_type="dataset",
        filename=f"sberquad/{split}-00000-of-00001.parquet",
    )
    return pd.read_parquet(path, engine="pyarrow", columns=COLUMNS)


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
