from functools import lru_cache
from hashlib import sha256
from math import fsum, isfinite, sqrt
from pathlib import Path
from threading import RLock
from typing import Protocol, Sequence

from app.answer_evaluation.errors import InputLimitError


DEFAULT_MODEL = "ai-forever/sbert_large_nlu_ru"
DEFAULT_REVISION = "89deeaa197d9d146e5763ac1f5fe32bf66817126"


class TextEncoder(Protocol):
    def encode(self, sentences: list[str]) -> Sequence[Sequence[float]]: ...


class SemanticSimilarityService:
    def __init__(
        self,
        model_name: str = DEFAULT_MODEL,
        model: TextEncoder | None = None,
        *,
        model_path: str | Path | None = None,
        revision: str | None = None,
        device: str | None = None,
        local_files_only: bool | None = None,
        max_tokens: int | None = None,
    ):
        if max_tokens is not None and (type(max_tokens) is not int or max_tokens <= 0):
            raise ValueError("SBERT max_tokens must be a positive integer")
        self.model_name = model_name
        self.model_path = Path(model_path).expanduser().resolve() if model_path is not None else None
        self.revision = revision
        if revision is None and model_path is None and model is None and model_name == DEFAULT_MODEL:
            self.revision = DEFAULT_REVISION
        self.device = device
        self.local_files_only = local_files_only
        self.max_tokens = max_tokens
        self._model = model
        self._lock = RLock()

    def _get_model(self) -> TextEncoder:
        with self._lock:
            if self._model is None:
                from sentence_transformers import SentenceTransformer

                source = self.model_path or self.model_name
                if self.model_path is not None and not self.model_path.is_dir():
                    raise FileNotFoundError(f"SBERT model directory does not exist: {self.model_path}")
                options = {}
                if self.device is not None:
                    options["device"] = self.device
                if self.revision is not None and self.model_path is None:
                    options["revision"] = self.revision
                if self.local_files_only is not None or self.model_path is not None:
                    options["local_files_only"] = (
                        self.local_files_only if self.local_files_only is not None else True
                    )
                self._model = SentenceTransformer(str(source), **options)
            return self._model

    def model_identity(self) -> str:
        location = sha256(str(self.model_path).encode("utf-8")).hexdigest()[:12] if self.model_path else None
        source = f"local:{self.model_path.name}:{location}" if self.model_path else self.model_name
        return f"{source}@{self.revision or 'unversioned'}"

    def warmup(self):
        self.encode(["Проверка модели."])

    def calculate(self, reference: str, student: str) -> float:
        for name, value in (("reference", reference), ("student", student)):
            if not isinstance(value, str):
                raise TypeError(f"{name} must be a string")
            if not value.strip():
                raise ValueError(f"{name} must not be empty")

        left, right = self.encode([reference, student])
        return self.compare_embeddings([left], [right])[0][0]

    def compare_many(self, references: list[str], students: list[str]) -> list[list[float]]:
        if not references:
            return []
        if not students:
            return [[] for _ in references]
        texts = list(dict.fromkeys(references + students))
        vectors = dict(zip(texts, self.encode(texts)))
        return self.compare_embeddings(
            [vectors[text] for text in references], [vectors[text] for text in students],
        )

    def encode(self, texts: list[str]) -> list[tuple[float, ...]]:
        if not texts:
            return []
        if any(not isinstance(text, str) or not text.strip() for text in texts):
            raise ValueError("Comparison fragments must be nonempty strings")
        with self._lock:
            model = self._get_model()
            self._check_token_limit(model, texts)
            embeddings = model.encode(texts)
        if len(embeddings) != len(texts):
            raise ValueError("Encoder returned an unexpected number of embeddings")
        vectors = []
        dimension = len(embeddings[0])
        for embedding in embeddings:
            vector = tuple(float(value) for value in embedding)
            if not vector or any(not isfinite(value) for value in vector):
                raise ValueError("Embeddings must have finite values and nonzero dimensions")
            if dimension != len(vector):
                raise ValueError("Embeddings must have equal dimensions")
            norm = sqrt(fsum(value * value for value in vector))
            if not isfinite(norm) or norm == 0:
                raise ValueError("Embeddings must have finite, nonzero norms")
            vectors.append(tuple(value / norm for value in vector))
        return vectors

    def _check_token_limit(self, model, texts):
        model_limit = getattr(model, "max_seq_length", None)
        limits = [limit for limit in (model_limit, self.max_tokens) if type(limit) is int and limit > 0]
        if not limits:
            return
        tokenizer = getattr(model, "tokenizer", None)
        if not callable(tokenizer):
            raise ValueError("SBERT token limits require a tokenizer")
        limit = min(limits)
        inputs = tokenizer(texts, truncation=False, padding=False, verbose=False)
        if any(len(tokens) > limit for tokens in inputs["input_ids"]):
            raise InputLimitError(f"Текст слишком длинный для SBERT. Лимит: {limit} токенов.")

    @staticmethod
    def compare_embeddings(
        references: Sequence[Sequence[float]], students: Sequence[Sequence[float]]
    ) -> list[list[float]]:
        if not references:
            return []
        if not students:
            return [[] for _ in references]
        dimension = len(references[0])
        if dimension == 0 or any(len(vector) != dimension for vector in (*references, *students)):
            raise ValueError("Embeddings must have equal, nonzero dimensions")

        def similarity(reference, student):
            value = fsum(a * b for a, b in zip(reference, student))
            if not isfinite(value):
                raise ValueError("Cosine similarity must be finite")
            return max(0.0, min(1.0, value))

        return [
            [similarity(reference, student) for student in students]
            for reference in references
        ]


@lru_cache(maxsize=1)
def _default_service() -> SemanticSimilarityService:
    return SemanticSimilarityService()


def calculate_similarity(reference: str, student: str) -> float:
    return _default_service().calculate(reference, student)
