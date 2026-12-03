import json
from collections import Counter
from pathlib import Path

from spacy.matcher import PhraseMatcher
from spacy.util import filter_spans

DEFAULT_DICTIONARY = Path(__file__).resolve().parent / "data" / "skills.json"


class SkillExtractor:
    def __init__(self, nlp, dictionary_path=DEFAULT_DICTIONARY):
        self.nlp = nlp
        self.matcher = PhraseMatcher(nlp.vocab, attr="LOWER")

        with open(dictionary_path, encoding="utf-8") as file:
            self.skill_aliases = json.load(file)

        self._build_matcher()

    def _build_matcher(self):
        seen = {}
        for canonical, aliases in self.skill_aliases.items():
            for alias in aliases:
                if alias in seen:
                    raise ValueError(
                        f"Вариант '{alias}' указан и у '{seen[alias]}', и у '{canonical}'"
                    )
                seen[alias] = canonical

            patterns = [self.nlp.make_doc(alias) for alias in aliases]
            self.matcher.add(canonical, patterns)

    def extract(self, doc) -> list:
        spans = self.matcher(doc, as_spans=True)

        return [
            {"text": span.text, "canonical": span.label_}
            for span in filter_spans(spans)
        ]

    def get_frequency(self, skills: list) -> dict:
        counts = Counter()

        for skill in skills:
            counts[skill["canonical"]] += 1

        return dict(counts)