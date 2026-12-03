import re
from hashlib import sha256


TOKEN_PATTERN = re.compile(
    r"(?:\.[a-zа-яё][a-zа-яё0-9]*|[a-zа-яё0-9]+(?:[._/\-][a-zа-яё0-9]+)*)"
    r"(?:\+\+(?:[0-9]+)?|#)?",
    re.IGNORECASE,
)
HYPHENS = str.maketrans({"‐": "-", "‑": "-"})


def tokenize(text: str) -> list[str]:
    return TOKEN_PATTERN.findall(text.translate(HYPHENS).lower())


def protect_technical_terms(text: str) -> tuple[str, dict[str, str]]:
    text = text.translate(HYPHENS)
    replacements = {}
    markers = {}
    used_tokens = set(tokenize(text))

    def replace(match):
        term = match.group()
        if not any(symbol in term for symbol in "._/+-#"):
            return term
        key = term.lower()
        if key not in markers:
            marker = sha256(key.encode("utf-8")).hexdigest()[:20]
            marker = marker.translate(str.maketrans("0123456789", "ghijklmnop"))
            while marker in used_tokens:
                marker += "x"
            used_tokens.add(marker)
            markers[key] = marker
            replacements[marker] = term
        marker = markers[key]
        if term.isupper():
            return marker.upper()
        if term[0].isupper():
            return marker.capitalize()
        return marker

    return TOKEN_PATTERN.sub(replace, text), replacements


def restore_technical_terms(phrase: str, replacements: dict[str, str]) -> str:
    return re.sub(
        r"\b[a-z]+\b",
        lambda match: replacements.get(match.group().lower(), match.group()),
        phrase,
        flags=re.IGNORECASE,
    )
