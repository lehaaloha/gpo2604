from dataclasses import dataclass
from hashlib import sha256
from math import isfinite
from pathlib import Path
from threading import RLock
import warnings

from app.answer_evaluation.errors import InputLimitError


DEFAULT_NLI_MODEL = "MoritzLaurer/mDeBERTa-v3-base-mnli-xnli"
DEFAULT_NLI_REVISION = "8adb042d524ecd5c26d3e3ba0e3fbcf7e2d0864c"
MODEL_DIRECTORY = Path(__file__).resolve().parents[3] / ".venv" / "models"


@dataclass(frozen=True)
class InferenceResult:
    entailment: float
    neutral: float
    contradiction: float

    def __post_init__(self):
        values = (self.entailment, self.neutral, self.contradiction)
        if not all(isfinite(value) and 0 <= value <= 1 for value in values):
            raise ValueError("NLI probabilities must be finite and between 0 and 1")
        if abs(sum(values) - 1) > 0.001:
            raise ValueError("NLI probabilities must sum to 1")


class InferenceService:
    def __init__(
        self,
        model_name=DEFAULT_NLI_MODEL,
        batch_size=8,
        *,
        model_path: str | Path | None = None,
        revision: str | None = None,
        device: str | None = None,
        local_files_only: bool | None = None,
        max_tokens: int | None = None,
        cache_dir: str | Path | None = None,
    ):
        if isinstance(batch_size, bool) or not isinstance(batch_size, int) or batch_size <= 0:
            raise ValueError("NLI batch_size must be a positive integer")
        if max_tokens is not None and (type(max_tokens) is not int or max_tokens <= 0):
            raise ValueError("NLI max_tokens must be a positive integer")
        self.model_name = model_name
        self.model_path = Path(model_path).expanduser().resolve() if model_path is not None else None
        self.revision = revision
        if revision is None and model_path is None and model_name == DEFAULT_NLI_MODEL:
            self.revision = DEFAULT_NLI_REVISION
        self.device = device if device is not None else "cpu"
        self.local_files_only = local_files_only
        self.max_tokens = max_tokens
        self.cache_dir = Path(cache_dir).expanduser().resolve() if cache_dir is not None else None
        self.batch_size = batch_size
        self._model = None
        self._tokenizer = None
        self._lock = RLock()

    def _load(self):
        with self._lock:
            if self._model is not None:
                return
            import torch
            from transformers import AutoModelForSequenceClassification, AutoTokenizer

            local = self._local_path()
            source = str(local) if local is not None else self.model_name
            options = {}
            if self.revision is not None and local is None:
                options["revision"] = self.revision
            if self.cache_dir is not None:
                options["cache_dir"] = str(self.cache_dir)
            if self.local_files_only is not None or local is not None:
                options["local_files_only"] = (
                    self.local_files_only if self.local_files_only is not None else True
                )
            tokenizer = AutoTokenizer.from_pretrained(source, **options)
            with warnings.catch_warnings():
                warnings.filterwarnings("ignore", message=r".*torch\.jit\.script.*deprecated.*", category=FutureWarning)
                model = AutoModelForSequenceClassification.from_pretrained(
                    source, dtype=torch.float32, use_safetensors=True, **options
                )
            if set(model.config.id2label.values()) != {"entailment", "neutral", "contradiction"}:
                raise ValueError("NLI model must provide entailment, neutral and contradiction labels")
            model.to(self.device)
            model.eval()
            self._tokenizer = tokenizer
            self._model = model

    def _local_path(self):
        if self.model_path is not None:
            if not self.model_path.is_dir():
                raise FileNotFoundError(f"NLI model directory does not exist: {self.model_path}")
            return self.model_path
        if self.model_name != DEFAULT_NLI_MODEL:
            return None
        local = MODEL_DIRECTORY / "nli"
        metadata = local / ".cache" / "huggingface" / "download" / "model.safetensors.metadata"
        if not (local / "model.safetensors").is_file() or not metadata.is_file():
            return None
        with metadata.open(encoding="utf-8") as file:
            return local if file.readline().strip() == self.revision else None

    def model_identity(self) -> str:
        location = sha256(str(self.model_path).encode("utf-8")).hexdigest()[:12] if self.model_path else None
        source = f"local:{self.model_path.name}:{location}" if self.model_path else self.model_name
        return f"{source}@{self.revision or 'unversioned'}"

    def warmup(self):
        self.predict_many([("Проверка модели.", "Проверка модели.")])

    def predict_many(self, pairs):
        requests = []
        for premise, hypothesis in pairs:
            if not isinstance(premise, str) or not isinstance(hypothesis, str):
                raise TypeError("NLI inputs must be strings")
            if not premise.strip() or not hypothesis.strip():
                raise ValueError("NLI inputs must not be empty")
            requests.append((premise, hypothesis))
        if not requests:
            return []
        import torch

        unique = list(dict.fromkeys(requests))
        results = {}
        with self._lock:
            self._load()
            limit = self._model.config.max_position_embeddings
            if self.max_tokens is not None:
                limit = min(limit, self.max_tokens)
            for start in range(0, len(unique), self.batch_size):
                batch = unique[start:start + self.batch_size]
                inputs = self._tokenizer(
                    [pair[0] for pair in batch], [pair[1] for pair in batch],
                    padding=True, truncation=False, return_tensors="pt", verbose=False,
                )
                if inputs["input_ids"].shape[1] > limit:
                    raise InputLimitError(f"Фрагмент слишком длинный для NLI. Лимит: {limit} токенов.")
                if self.device != "cpu":
                    inputs = inputs.to(self.device)
                with torch.inference_mode():
                    probabilities = self._model(**inputs).logits.softmax(dim=-1).tolist()
                if len(probabilities) != len(batch) or any(len(row) != 3 for row in probabilities):
                    raise ValueError("NLI model returned an unexpected probability shape")
                for pair, values in zip(batch, probabilities):
                    labels = {self._model.config.id2label[index]: value for index, value in enumerate(values)}
                    results[pair] = InferenceResult(**labels)
        return [results[pair] for pair in requests]
