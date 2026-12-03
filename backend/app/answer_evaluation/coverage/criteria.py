import re
from dataclasses import dataclass
from hashlib import sha256

from app.answer_evaluation.errors import InputLimitError

from .fragments import fragment_spans, is_keyword_list
from .tokenizer import tokenize


@dataclass(frozen=True)
class Criterion:
    id: str
    text: str
    source: str
    start: int
    end: int
    tags: tuple[str, ...]
    weight: float = 1.0


def literal_key(text: str) -> str:
    return " ".join(text.casefold().replace("ё", "е").strip().rstrip(".!?;").split())


def build_criteria(reference, coverage_service, *, max_criteria=None):
    seen = set()
    criteria = []
    morph = coverage_service.morph
    for fragment in fragment_spans(reference, morph, max_words=len(reference) or 1, resolve_pronouns=True):
        key = literal_key(fragment.text)
        if key in seen or not tokenize(key) or is_keyword_list(fragment.text, morph):
            continue
        if max_criteria is not None and len(criteria) >= max_criteria:
            raise InputLimitError("В эталоне слишком много утверждений.")
        seen.add(key)
        tags = tuple(coverage_service.extract_concepts(fragment.text))
        criteria.append(Criterion(
            id=sha256(key.encode("utf-8")).hexdigest()[:16],
            text=fragment.text, source=fragment.source, start=fragment.start, end=fragment.end, tags=tags,
        ))
    return tuple(criteria)


def technical_terms(text, normalize):
    return {token for token in normalize(text) if re.search(r"[a-z0-9._/+#-]", token)}
