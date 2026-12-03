import re
from dataclasses import dataclass, asdict
from math import ceil

from .tokenizer import protect_technical_terms, restore_technical_terms, tokenize
from .fragments import split_statements


@dataclass
class CoverageResult:
    coverage: float
    matched_concepts: int
    total_concepts: int
    concepts: list[str]
    matches: list[dict]

    def to_dict(self):
        return asdict(self)


class CoverageService:
    def __init__(
        self,
        extractor="yake",
        top_k=10,
        phrase_match_threshold=1.0
    ):
        if extractor not in {"yake", "rake"}:
            raise ValueError("extractor must be 'yake' or 'rake'")
        if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k <= 0:
            raise ValueError("top_k must be a positive integer")
        if not 0.0 < phrase_match_threshold <= 1.0:
            raise ValueError("phrase_match_threshold must be between 0 and 1")

        self.extractor = extractor
        self.top_k = top_k
        self.phrase_match_threshold = phrase_match_threshold

        try:
            import pymorphy3
            self.morph = pymorphy3.MorphAnalyzer()
        except ImportError:
            self.morph = None

    def assess(self, reference_answer, student_answer):
        reference_answer = self._validate(reference_answer, "reference_answer")
        student_answer = self._validate(student_answer, "student_answer")

        weighted_concepts = self.extract_weighted_concepts(reference_answer)
        weighted_concepts = self._remove_nested_concepts_weighted(weighted_concepts)
        student_fragments = split_statements(student_answer, self.morph)
        reference_fragments = split_statements(reference_answer, self.morph)
        reference_tokens = [(fragment, set(self._normalize(fragment))) for fragment in reference_fragments]
        student_tokens = [(fragment, self._normalize(fragment)) for fragment in student_fragments]

        def reference_for(concept):
            tokens = set(self._concept_tokens(concept))
            return next((fragment for fragment, normalized in reference_tokens
                         if tokens and tokens <= normalized), "")

        selected = [(item, reference_for(item["concept"])) for item in weighted_concepts]
        for fragment in reference_fragments:
            sources = [source for _, source in selected]
            if len(reference_fragments) == 1 or fragment in sources:
                continue
            replace = None
            if len(selected) >= self.top_k:
                replace = next((index for index in reversed(range(len(sources)))
                                if not sources[index] or sources.count(sources[index]) > 1), None)
                if replace is None:
                    break
            names = {item["concept"].casefold() for item, _ in selected}
            for item in self.extract_weighted_concepts(fragment):
                if item["concept"].casefold() not in names:
                    if replace is not None:
                        selected.pop(replace)
                    selected.append((item, fragment))
                    break

        matches = []
        for item, reference_fragment in selected:
            concept = item["concept"]
            weight = item["weight"]
            concept_tokens = self._concept_tokens(concept)
            student_fragment = next((fragment for fragment, normalized in student_tokens
                                     if self._match_concept(concept_tokens, normalized)), "")
            matched = bool(student_fragment)

            matches.append({
                "concept": concept,
                "weight": weight,
                "matched": matched,
                "method": "lexical",
                "reference_fragment": reference_fragment,
                "student_fragment": student_fragment,
            })

        total_concepts = len(matches)
        matched_concepts = sum(1 for item in matches if item["matched"])
        total_weight = sum(item["weight"] for item in matches)

        coverage = (
            sum(item["weight"] for item in matches if item["matched"])
            / total_weight
            if total_weight > 0
            else 0.0
        )

        return CoverageResult(
            coverage=coverage,
            matched_concepts=matched_concepts,
            total_concepts=total_concepts,
            concepts=[item["concept"] for item in matches],
            matches=matches
        )

    def extract_weighted_concepts(self, text):
        if self.extractor == "yake":
            import yake

            extractor = yake.KeywordExtractor(
                lan="ru",
                n=2,
                dedupLim=0.85,
                top=self.top_k
            )
            protected_text, replacements = protect_technical_terms(text)
            keywords = extractor.extract_keywords(protected_text)

            items = [
                (restore_technical_terms(phrase, replacements), 1 / (1 + max(score, 0)))
                for phrase, score in keywords
            ]
        else:
            from rake_nltk import Rake

            extractor = Rake(
                stopwords=self._stop_words(),
                min_length=1,
                max_length=2,
                include_repeated_phrases=False,
                sentence_tokenizer=self._split_sentences,
                word_tokenizer=self._tokenize
            )
            extractor.extract_keywords_from_text(text)
            if not extractor.get_ranked_phrases_with_scores():
                extractor.max_length = 4
                extractor.extract_keywords_from_text(text)
            items = [
                (phrase, score)
                for score, phrase in extractor.get_ranked_phrases_with_scores()
            ]

        result = []

        for phrase, raw_weight in items:
            phrase = phrase.strip()

            if not phrase or not self._concept_tokens(phrase):
                continue

            weight = float(raw_weight)
            result.append({"concept": phrase, "weight": weight})

            if len(result) >= self.top_k:
                break

        return self._normalize_weights(result)

    def _normalize_weights(self, items):
        if not items:
            return []

        maximum = max(item["weight"] for item in items)

        if maximum <= 0:
            equal_weight = 1.0
            return [
                {"concept": item["concept"], "weight": equal_weight}
                for item in items
            ]

        return [
            {
                "concept": item["concept"],
                "weight": item["weight"] / maximum
            }
            for item in items
        ]

    def _remove_nested_concepts_weighted(self, items):
        normalized = [
            (item, set(self._concept_tokens(item["concept"])))
            for item in items
        ]

        result = []

        for i, (item, tokens) in enumerate(normalized):
            nested = any(
                i != j and len(tokens) < len(other_tokens)
                and tokens.issubset(other_tokens)
                for j, (_, other_tokens) in enumerate(normalized)
            )

            if not nested:
                result.append(item)

        return result

    def extract_concepts(self, text):
        return [
            item["concept"]
            for item in self.extract_weighted_concepts(text)
        ]

    def _normalize(self, text):
        tokens = self._tokenize(text)
        normalized = []

        for token in tokens:
            token = token.replace("ё", "е")

            if self.morph is not None and re.fullmatch(r"[а-я]+", token):
                parsed = self.morph.parse(token)
                if parsed:
                    token = parsed[0].normal_form

            normalized.append(token)

        return normalized

    def _concept_tokens(self, concept):
        return [
            token for token in self._normalize(concept)
            if token not in self._stop_words()
        ]

    def _match_concept(self, concept_tokens, student_tokens):
        if not concept_tokens:
            return False

        if len(concept_tokens) == 1:
            return concept_tokens[0] in student_tokens

        student_set = set(student_tokens)
        matched_words = sum(1 for token in concept_tokens if token in student_set)
        required_words = max(
            1,
            ceil(len(concept_tokens) * self.phrase_match_threshold)
        )

        return matched_words >= required_words

    def _split_sentences(self, text):
        return [
            part.strip()
            for part in re.split(r"(?<=[.!?])\s+|\n+", text.strip())
            if part.strip()
        ]

    def _tokenize(self, text):
        return tokenize(text)

    def _stop_words(self):
        return {
            "и", "или", "но", "а", "что", "это", "как", "для",
            "при", "по", "из", "на", "в", "во", "с", "со", "к",
            "ко", "у", "о", "об", "от", "до", "за", "под", "над",
            "не", "ни", "же", "бы", "был", "была", "были", "быть",
            "есть", "этот", "эта", "эти", "этих", "того", "так",
            "только", "может", "можно", "является", "являются",
            "через", "после", "перед", "между", "более", "менее",
            "один", "одна", "одно", "одни", "также", "свой",
            "своя", "свои", "его", "ее", "их"
        }

    def _validate(self, value, name):
        if not isinstance(value, str):
            raise TypeError(f"{name} must be a string")
        if not value.strip():
            raise ValueError(f"{name} must not be empty")
        return value


def calculate_coverage(reference_answer, student_answer, extractor="yake", top_k=10):
    service = CoverageService(extractor=extractor, top_k=top_k)
    return service.assess(reference_answer, student_answer).to_dict()


__all__ = [
    "CoverageService",
    "CoverageResult",
    "calculate_coverage"
]
