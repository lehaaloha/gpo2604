import re
from dataclasses import dataclass

from .criteria import Criterion, literal_key, technical_terms
from .fragments import Fragment, fragment_spans, is_keyword_list, property_text
from .quantities import compare_quantities


ONCE = re.compile(r"\b(?:только\s+)?(?:один\s+раз|однократно|единожды)\b")
MULTIPLE = re.compile(r"\b(?:несколько\s+раз|многократно|неоднократно|более\s+одного\s+раза)\b")
REPEAT = re.compile(r"\bповтор(?:яет|яют|яется|яются|ять|яться|ит|ить)\b")
PER_ITERATION = re.compile(r"\b(?:за|на|в)\s+(?:(?:одну|одной|каждую|каждой)\s+)?итераци[ию]\b")


def repetition_conflict(reference, fragment, similarity):
    if similarity < 0.75:
        return False
    reference = reference.lower()
    fragment = fragment.lower()

    def is_once(text):
        return (ONCE.search(text) and not PER_ITERATION.search(text)
                and not re.search(r"\bне\s+(?:только\s+)?(?:один\s+раз|однократно|единожды)\b", text))

    return bool(
        (is_once(fragment) and not MULTIPLE.search(fragment) and not is_once(reference)
         and (MULTIPLE.search(reference) or REPEAT.search(reference)))
        or (is_once(reference) and not is_once(fragment) and MULTIPLE.search(fragment))
    )


@dataclass(frozen=True)
class Evidence:
    text: str
    start: int
    end: int
    similarity: float
    reason: str


@dataclass(frozen=True)
class CriterionResult:
    criterion: Criterion
    status: str
    support: Evidence | None = None
    opposition: Evidence | None = None
    candidate: Evidence | None = None


@dataclass(frozen=True)
class Candidate:
    fragment: Fragment
    similarity: float
    shares_property: bool
    rank: int
    pair: tuple[str, str] | None = None
    status: str | None = None
    reason: str = ""
    quantity_mismatch: bool = False


class ConceptMatcher:
    def __init__(self, coverage_service, inference_service, *, semantic_threshold=0.55,
                 entailment_threshold=0.6, contradiction_threshold=0.6, max_candidates=3):
        for value in (semantic_threshold, entailment_threshold, contradiction_threshold):
            if not 0 < value <= 1:
                raise ValueError("Порог должен быть в диапазоне (0, 1].")
        if not isinstance(max_candidates, int) or isinstance(max_candidates, bool) or max_candidates < 1:
            raise ValueError("Ожидается положительный лимит фрагментов.")
        self.coverage_service = coverage_service
        self.inference_service = inference_service
        self.semantic_threshold = semantic_threshold
        self.entailment_threshold = entailment_threshold
        self.contradiction_threshold = contradiction_threshold
        self.max_candidates = max_candidates

    def fragments(self, student):
        morph = self.coverage_service.morph
        return [fragment for fragment in fragment_spans(student, morph, max_words=len(student) or 1, resolve_pronouns=True)
                if self.coverage_service._tokenize(fragment.text) and not is_keyword_list(fragment.text, morph)]

    def verify(self, criteria, fragments, scores, relative_tolerance=0.0):
        if len(scores) != len(criteria) or any(len(row) != len(fragments) for row in scores):
            raise ValueError("Unexpected similarity matrix shape")
        references = [set(self.coverage_service._concept_tokens(criterion.text)) for criterion in criteria]
        selected = [[] for _ in criteria]
        for column, fragment in enumerate(fragments):
            candidates = [self._candidate(
                criterion.text, fragment, float(scores[index][column]),
                self._unique_words(references, index), relative_tolerance,
            ) for index, criterion in enumerate(criteria)]
            anchors = {index for index, candidate in enumerate(candidates)
                       if candidate and candidate.rank >= 2}
            for index, candidate in enumerate(candidates):
                if candidate is None:
                    continue
                if anchors and index not in anchors and not candidate.shares_property:
                    continue
                selected[index].append(candidate)

        for index, candidates in enumerate(selected):
            direct = [candidate for candidate in candidates if candidate.rank == 3]
            remaining = sorted((candidate for candidate in candidates if candidate.rank != 3),
                               key=lambda item: (item.rank, item.similarity), reverse=True)
            selected[index] = direct + remaining[:self.max_candidates]
        pairs = list(dict.fromkeys(candidate.pair for row in selected for candidate in row if candidate.pair))
        inferences = self.inference_service.predict_many(pairs) if pairs else []
        if len(inferences) != len(pairs):
            raise RuntimeError("NLI returned an unexpected number of results")
        predictions = dict(zip(pairs, inferences))
        return tuple(self._result(criterion, row, predictions) for criterion, row in zip(criteria, selected))

    @staticmethod
    def _unique_words(references, index):
        others = set().union(*(tokens for i, tokens in enumerate(references) if i != index))
        return references[index] - others

    def _candidate(self, reference, fragment, similarity, unique_words, relative_tolerance):
        student = fragment.text
        quantities = compare_quantities(reference, student, relative_tolerance)
        normalize = self.coverage_service._normalize
        expected_tech = technical_terms(quantities.reference_without_quantities, normalize)
        actual_tech = technical_terms(quantities.student_without_quantities, normalize)
        comparable_units = quantities.status in {"none", "equal", "different", "incompatible"}
        same_action = literal_key(quantities.reference) == literal_key(quantities.student)
        same_claim = literal_key(reference) == literal_key(student)
        changed_quantity = quantities.status in {"different", "incompatible"}
        property_words = self._property_words(quantities.reference_without_quantities)
        student_words = set(self.coverage_service._concept_tokens(quantities.student_without_quantities))
        shared = property_words & student_words
        shares_property = bool(shared & unique_words or len(shared) >= 2)
        if similarity < self.semantic_threshold and not (same_claim or same_action or shares_property):
            return None

        if same_claim or (same_action and quantities.status == "equal"):
            reason = "equivalent_quantity" if not same_claim else "literal_match"
            return Candidate(fragment, similarity, True, 3, status="confirmed", reason=reason)
        if self._different_named_subject(reference, student):
            return None
        if not expected_tech.issubset(actual_tech):
            return Candidate(fragment, similarity, shares_property, 1, status="missing", reason="technical_mismatch")
        if not comparable_units:
            uncertain = quantities.status != "missing" and (shares_property or similarity >= 0.75)
            status = "uncertain" if uncertain else "missing"
            return Candidate(fragment, similarity, shares_property, int(shares_property),
                             status=status, reason=f"quantity_{quantities.status}")
        if same_action and changed_quantity:
            return Candidate(fragment, similarity, True, 3, status="contradicted", reason="quantity_mismatch")
        if self._opposite_polarity(quantities.reference, quantities.student):
            return Candidate(fragment, similarity, True, 3, status="contradicted", reason="explicit_negation")
        if shares_property and repetition_conflict(reference, student, similarity):
            return Candidate(fragment, similarity, True, 3, status="contradicted", reason="repetition_mismatch")

        return Candidate(fragment, similarity, shares_property, 2 if shares_property else 0,
                         pair=(quantities.student, quantities.reference), quantity_mismatch=changed_quantity)

    def _property_words(self, text):
        value = property_text(text, self.coverage_service.morph)
        return set(self.coverage_service._concept_tokens(value)) - {"величина"}

    def _different_named_subject(self, reference, student):
        morph = self.coverage_service.morph
        if morph is None:
            return False

        def actor(text):
            for word in re.findall(r"[А-Яа-яЁё]+", text):
                if not word[0].isupper():
                    continue
                tag = morph.parse(word)[0].tag
                if tag.case == "nomn" and any(name in tag for name in ("Name", "Surn")):
                    return word.casefold()
            return None

        left, right = actor(reference), actor(student)
        return bool(left and right and left != right)

    def _opposite_polarity(self, reference, student):
        morph = self.coverage_service.morph
        if morph is None:
            return False
        for positive, negative in ((reference, student), (student, reference)):
            text = literal_key(negative)
            matches = list(re.finditer(r"\bне\s+([а-яё]+)", text))
            if len(matches) != 1:
                continue
            match = matches[0]
            if morph.parse(match[1])[0].tag.POS == "VERB":
                if literal_key(positive) == text[:match.start()] + text[match.start(1):]:
                    verbs = sum(morph.parse(word)[0].tag.POS == "VERB" for word in re.findall(r"[а-яё]+", text))
                    return verbs == 1
        return False

    def _decision(self, candidate, inference):
        if candidate.status:
            return candidate.status, candidate.reason
        if inference is None:
            return "missing", "no_evidence"
        supports = inference.entailment >= self.entailment_threshold and (
            inference.entailment > max(inference.neutral, inference.contradiction)
        )
        contradicts = inference.contradiction >= self.contradiction_threshold and (
            inference.contradiction > max(inference.neutral, inference.entailment)
        )
        if candidate.quantity_mismatch:
            if supports and (candidate.shares_property or candidate.similarity >= 0.75):
                return "contradicted", "quantity_mismatch"
            if not candidate.shares_property:
                return "missing", "no_evidence"
            return "uncertain", "quantity_alignment_uncertain"
        if supports:
            return "confirmed", "entailment"
        if contradicts and candidate.shares_property:
            return "contradicted", "contradiction"
        if candidate.shares_property and (contradicts or 0.30 <= inference.entailment < self.entailment_threshold):
            return "uncertain", "uncertain_inference"
        return "missing", "no_evidence"

    def _result(self, criterion, candidates, predictions):
        found = {}
        rankings = {}
        for candidate in candidates:
            status, reason = self._decision(candidate, predictions.get(candidate.pair))
            ranking = (candidate.rank, candidate.similarity)
            if status not in rankings or ranking > rankings[status]:
                rankings[status] = ranking
                fragment = candidate.fragment
                found[status] = Evidence(fragment.source, fragment.start, fragment.end, candidate.similarity, reason)
        support = found.get("confirmed")
        opposition = found.get("contradicted")
        candidate = found.get("uncertain") or found.get("missing")
        if support and opposition:
            status = "conflicting"
        elif support:
            status = "confirmed"
        elif opposition:
            status = "contradicted"
        elif "uncertain" in found:
            status = "uncertain"
        else:
            status = "missing"
        return CriterionResult(criterion, status, support, opposition, candidate)
