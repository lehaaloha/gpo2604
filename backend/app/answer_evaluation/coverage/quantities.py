import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, localcontext


@dataclass(frozen=True)
class Unit:
    dimension: str
    symbol: str
    numerator: Decimal
    denominator: Decimal
    offset: Decimal

    def convert(self, value: Decimal) -> Decimal:
        return (value + self.offset) * self.numerator / self.denominator


UNIT_GROUPS = (
    ("length", "м", "1", "1", "0", "м m метр метра метров метры метре метрах метру метрами"),
    ("length", "м", "1000", "1", "0", "км km километр километра километров километры километре километрах"),
    ("length", "м", "1", "100", "0", "см cm сантиметр сантиметра сантиметров сантиметры сантиметре сантиметрах"),
    ("length", "м", "1", "1000", "0", "мм mm миллиметр миллиметра миллиметров миллиметры миллиметре миллиметрах"),
    ("mass", "кг", "1", "1", "0", "кг kg килограмм килограмма килограммов килограммы килограмме"),
    ("mass", "кг", "1", "1000", "0", "г g грамм грамма граммов граммы грамме"),
    ("mass", "кг", "1", "1000000", "0", "мг mg миллиграмм миллиграмма миллиграммов миллиграммы"),
    ("mass", "кг", "1000", "1", "0", "т t тонна тонны тонн тонне тоннах"),
    ("duration", "с", "1", "1", "0", "с s сек секунда секунду секунды секунд секунде секундах"),
    ("duration", "с", "60", "1", "0", "мин min минута минуты минут минуту минуте минутах"),
    ("duration", "с", "3600", "1", "0", "ч h час часа часов часы часе часах"),
    ("volume", "л", "1", "1", "0", "л l литр литра литров литры литре литрах"),
    ("volume", "л", "1", "1000", "0", "мл ml миллилитр миллилитра миллилитров миллилитры"),
    ("speed", "м/с", "1", "1", "0", "м/с m/s"),
    ("speed", "м/с", "1", "1", "0", "метр в секунду|метра в секунду|метров в секунду"),
    ("speed", "м/с", "5", "18", "0", "км/ч km/h"),
    ("speed", "м/с", "5", "18", "0", "километр в час|километра в час|километров в час"),
    ("temperature", "°C", "1", "1", "0", "°c °с"),
    ("temperature", "°C", "1", "1", "0", "градус Цельсия|градуса Цельсия|градусов Цельсия|градус по Цельсию|градуса по Цельсию|градусов по Цельсию"),
    ("temperature", "°C", "5", "9", "-32", "°f"),
    ("temperature", "°C", "5", "9", "-32", "градус Фаренгейта|градуса Фаренгейта|градусов Фаренгейта|градус по Фаренгейту|градуса по Фаренгейту|градусов по Фаренгейту"),
    ("percentage", "%", "1", "1", "0", "% процент процента процентов"),
    ("element_count", "элементов", "1", "1", "0", "элемент элемента элементов элементы"),
    ("iteration_count", "итераций", "1", "1", "0", "итерация итерации итераций итерацию"),
)
UNITS = {}
for dimension, symbol, numerator, denominator, offset, aliases in UNIT_GROUPS:
    unit = Unit(dimension, symbol, Decimal(numerator), Decimal(denominator), Decimal(offset))
    names = aliases.split("|") if "|" in aliases else aliases.split()
    UNITS.update(dict.fromkeys((name.casefold() for name in names), unit))

SPACE = r"[ \t\u00a0\u202f]"
NUMBER = r"[+\-−]?(?:\d{1,3}(?:" + SPACE + r"\d{3}){1,6}|\d{1,24})(?:[.,]\d{1,24})?(?:[eE][+\-]?\d{1,2})?"
UNIT_PATTERN = "|".join(
    re.escape(alias).replace(r"\ ", SPACE + "+").replace("/", SPACE + "*/" + SPACE + "*").replace("°", "°" + SPACE + "*")
    for alias in sorted(UNITS, key=len, reverse=True)
)
UNIT_KEYS = {alias.replace(" ", ""): unit for alias, unit in UNITS.items()}
QUANTITY = re.compile(
    r"(?<![\w.,])(?P<number>" + NUMBER + ")" + SPACE
    + r"*(?P<unit>" + UNIT_PATTERN + r")(?![\w²³]|" + SPACE + r"*[/^])",
    re.IGNORECASE,
)
QUALIFIER = re.compile(
    r"(?:[≈~<>≤≥±]|\b(?:не\s+(?:более|менее|больше|меньше)|более|менее|больше|меньше"
    r"|около|примерно|приблизительно|почти|минимум|максимум|свыше|от|между))\s*$",
    re.IGNORECASE,
)
RANGE_PREFIX = re.compile(
    r"\d\s*(?:[-–—−/±]|(?:[а-яёa-z°%]+\s+)?до)\s*$|\bмежду\s+"
    + NUMBER + r"\s*(?:[а-яёa-z°%]+\s+)?и\s*$",
    re.IGNORECASE,
)
TEMPERATURE_DELTA = re.compile(r"\bна\s*$|\b(?:разниц[аыеу]|разност[ьи]|дельт[аыу])\b", re.IGNORECASE)
UNSUPPORTED = re.compile(
    r"(?<!\w)" + NUMBER
    + r"\s*(?:(?:мм|см|км|м|m)(?:[²³]|\^?[23])|ft|mi|mph|°k"
      r"|дюйм(?:а|ов)?|фут(?:а|ов)?|ярд(?:а|ов)?|мил(?:я|и|ь))(?!\w)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Quantity:
    start: int
    end: int
    unit: Unit
    value: Decimal

    def render(self) -> str:
        number = format(self.value, "f")
        if "." in number:
            number = number.rstrip("0").rstrip(".")
        return f"{number} {self.unit.symbol}"


@dataclass(frozen=True)
class QuantityComparison:
    status: str
    reference: str
    student: str
    reference_without_quantities: str
    student_without_quantities: str


def _extract(text: str) -> tuple[list[Quantity], bool]:
    quantities = []
    ambiguous = bool(UNSUPPORTED.search(text))
    for match in QUANTITY.finditer(text):
        prefix = text[max(0, match.start() - 80):match.start()]
        if QUALIFIER.search(prefix) or RANGE_PREFIX.search(prefix):
            ambiguous = True
        token = re.sub(r"\s+", "", match["number"]).replace(",", ".").replace("−", "-")
        unit = UNIT_KEYS[re.sub(r"\s+", "", match["unit"]).casefold()]
        if unit.dimension == "temperature" and TEMPERATURE_DELTA.search(prefix):
            ambiguous = True
        with localcontext() as context:
            context.prec = 100
            value = unit.convert(Decimal(token))
        quantities.append(Quantity(match.start(), match.end(), unit, value.copy_abs() if not value else value))
    return quantities, ambiguous


def _substitute(text: str, spans: list[Quantity], replacements: list[str]) -> str:
    parts = []
    cursor = 0
    for quantity, replacement in zip(spans, replacements):
        parts.extend((text[cursor:quantity.start], replacement))
        cursor = quantity.end
    return "".join(parts) + text[cursor:]


def _context_key(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.casefold().replace("ё", "е")))


def compare_quantities(reference: str, student: str, relative_tolerance: float = 0.0) -> QuantityComparison:
    try:
        tolerance = Decimal(str(relative_tolerance))
    except InvalidOperation as error:
        raise ValueError("relative_tolerance must be between 0 and 1") from error
    if not tolerance.is_finite() or not 0 <= tolerance <= 1:
        raise ValueError("relative_tolerance must be between 0 and 1")
    expected, ambiguous_reference = _extract(reference)
    observed, ambiguous_student = _extract(student)

    if not expected and not ambiguous_reference:
        return QuantityComparison("none", reference, student, reference, student)

    reference_context = _substitute(reference, expected, [" величина "] * len(expected))
    student_context = _substitute(student, observed, [" величина "] * len(observed))

    def result(status, normalized_reference=reference, normalized_student=student):
        return QuantityComparison(status, normalized_reference, normalized_student,
                                  reference_context, student_context)

    if ambiguous_reference or ambiguous_student:
        return result("ambiguous")
    if not observed:
        return result("missing")
    if len(expected) != len(observed):
        return result("ambiguous")
    if len(expected) > 1 and _context_key(reference_context) != _context_key(student_context):
        return result("ambiguous")
    reference_values = [quantity.render() for quantity in expected]
    normalized_reference = _substitute(reference, expected, reference_values)
    aligned_student = _substitute(student, observed, reference_values)
    if any(left.unit.dimension != right.unit.dimension for left, right in zip(expected, observed)):
        return result("incompatible", normalized_reference, aligned_student)
    with localcontext() as context:
        context.prec = 100
        all_equal = all(abs(left.value - right.value) <= abs(left.value) * tolerance
                        for left, right in zip(expected, observed))
    return result("equal" if all_equal else "different", normalized_reference, aligned_student)
