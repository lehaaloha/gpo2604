import re
from dataclasses import dataclass


_WORD = re.compile(r"[а-яё]+", re.IGNORECASE)
_SENTENCE_BREAK = re.compile(r"(?<=[.!?;…])\s+|\n+")
_COORDINATION = re.compile(r",?\s+(?P<conjunction>и|а|но)\s+", re.IGNORECASE)
_ABBREVIATION = re.compile(r"\b(?:т\.(?:\s*[едп]\.)?|см\.|напр\.|рис\.|табл\.)$", re.IGNORECASE)
_UNSPLIT_SCOPE = re.compile(r"\b(?:если|пока|когда|либо|или|не\s+только)\b", re.IGNORECASE)
_PRONOUN = re.compile(r"^(он|она|оно|они)\b", re.IGNORECASE)


@dataclass(frozen=True)
class Fragment:
    text: str
    source: str
    start: int
    end: int


def is_keyword_list(text, morph):
    if morph is None or text.count(",") < 2:
        return False
    words = re.findall(r"[а-яё]+", text, re.IGNORECASE)
    return bool(words) and not any(
        morph.parse(word)[0].tag.POS in {"VERB", "PRTS", "ADJS"} for word in words
    )


def _sentence_ranges(text):
    start = 0
    for boundary in _SENTENCE_BREAK.finditer(text):
        prefix = text[start:boundary.start()]
        following = text[boundary.end():boundary.end() + 1]
        if "\n" not in boundary.group() and following.islower() and _ABBREVIATION.search(prefix):
            continue
        yield start, boundary.start()
        start = boundary.end()
    yield start, len(text)


def _tag(word, morph):
    return morph.parse(word)[0].tag


def _verb(text, morph):
    return next((word for word in _WORD.finditer(text) if _tag(word.group(), morph).POS == "VERB"), None)


def _subject(prefix, morph):
    prefix = prefix.strip()
    prefix = re.sub(r"(?:^|\s)(?:не|ни)\s*$", "", prefix, flags=re.IGNORECASE).strip()
    if not re.fullmatch(r"[а-яё]+(?:\s+[а-яё]+)*", prefix, re.IGNORECASE):
        return "", None
    words = prefix.split()
    tags = [_tag(word, morph) for word in words]
    head = next((index for index, tag in enumerate(tags)
                 if tag.POS in {"NOUN", "NPRO"} and getattr(tag, "case", None) in {"nomn", None}), None)
    if head is None or any(tag.POS not in {"ADJF", "PRTF"} for tag in tags[:head]):
        return "", None
    if any(getattr(tag, "case", None) != "gent" for tag in tags[head + 1:]):
        return "", None
    return prefix, tags[head]


def _clauses(sentence, morph):
    whole = [(0, len(sentence), "")]
    if morph is None or _UNSPLIT_SCOPE.search(sentence) or re.search(r'["«»()]', sentence):
        return whole
    boundaries = list(_COORDINATION.finditer(sentence))
    if not boundaries:
        return whole
    ranges = list(zip([0] + [item.end() for item in boundaries], [item.start() for item in boundaries] + [len(sentence)]))
    parts = [sentence[start:end] for start, end in ranges]
    verbs = [_verb(part, morph) for part in parts]
    if not all(verbs):
        return whole

    left_prefix = parts[0][:verbs[0].start()]
    subject, _ = _subject(left_prefix, morph)
    clauses = [(*ranges[0], "")]
    for bounds, part, verb, boundary in zip(ranges[1:], parts[1:], verbs[1:], boundaries):
        prefix = part[:verb.start()].strip()
        explicit, _ = _subject(prefix, morph)
        if explicit:
            subject = explicit
            inherited = ""
        else:
            words = prefix.lower().split()
            if not subject or any(word not in {"не", "ни"} and _tag(word, morph).POS != "ADVB" for word in words):
                return whole
            if boundary["conjunction"].lower() == "и" and re.search(r"\b(?:не|ни)\b", left_prefix, re.IGNORECASE):
                return whole
            inherited = subject
        clauses.append((*bounds, inherited))
        left_prefix = prefix
    return clauses


def _antecedent(sentence, pronoun, morph):
    predicate = _verb(sentence, morph)
    if predicate is None:
        return ""
    subject, tag = _subject(sentence[:predicate.start()], morph)
    if tag is None or tag.POS != "NOUN":
        return ""
    pronoun_tag = _tag(pronoun, morph)
    number = getattr(pronoun_tag, "number", None)
    gender = getattr(pronoun_tag, "gender", None)
    if not number or getattr(tag, "number", None) != number:
        return ""
    if gender and getattr(tag, "gender", None) != gender:
        return ""
    if any(
        other.POS == "NOUN" and getattr(other, "number", None) == number
        and (gender is None or getattr(other, "gender", None) == gender)
        for other in (_tag(word.group(), morph) for word in _WORD.finditer(sentence[predicate.end():]))
    ):
        return ""
    return subject


def fragment_spans(text, morph=None, max_words=64, *, resolve_pronouns=False):
    if max_words < 1:
        raise ValueError("max_words must be positive")
    result = []
    previous_sentence = ""
    for start, end in _sentence_ranges(text):
        sentence = text[start:end]
        if not sentence.strip():
            continue
        for left, right, inherited in _clauses(sentence, morph):
            clause = sentence[left:right]
            words = list(re.finditer(r"\S+", clause))
            for index in range(0, len(words), max_words):
                chunk = words[index:index + max_words]
                first = start + left + chunk[0].start()
                last = start + left + chunk[-1].end()
                source = text[first:last]
                statement = " ".join(source.split())
                if inherited and index == 0:
                    statement = f"{inherited} {statement}"
                if resolve_pronouns and morph is not None and (pronoun := _PRONOUN.match(statement)):
                    subject = _antecedent(previous_sentence, pronoun.group(), morph)
                    if subject:
                        statement = subject + statement[pronoun.end():]
                result.append(Fragment(statement, source, first, last))
        previous_sentence = sentence
    return result


def split_statements(text, morph=None, max_words=64):
    return list(dict.fromkeys(fragment.text for fragment in fragment_spans(text, morph, max_words)))


def property_text(text, morph):
    if morph is None:
        return text
    verb = _verb(text, morph)
    if verb is None:
        return text
    _, tag = _subject(text[:verb.start()], morph)
    return text[verb.start():] if tag is not None else text
