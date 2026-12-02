from pathlib import Path
import csv

from resume_analyzer import ResumeAnalyzer
from skill_extractor import SkillExtractor

RESUME_DIR = Path(r"C:\Users\hdfsh\Desktop\Education\ГПО\data_raw\inid\sample_resumes")
ANNOTATIONS = RESUME_DIR / "annotations.csv"

# Словарь модуля объединяет эти навыки в один канонический.
# Приводим эталон к тем же именам, иначе одно и то же
# посчитается и пропуском, и лишним.
GOLD_TO_MODULE = {
    "sql server": "sql",
    "mysql": "sql",
}


def parse_skills(cell: str) -> set[str]:
    skills = set()
    for skill in cell.split(","):
        skill = skill.strip().lower()
        if skill:
            skills.add(GOLD_TO_MODULE.get(skill, skill))
    return skills


analyzer = ResumeAnalyzer()
extractor = SkillExtractor(analyzer.nlp)

with ANNOTATIONS.open(encoding="utf-8") as file:
    rows = list(csv.DictReader(file, delimiter=";"))

tp_total = fp_total = fn_total = 0

for row in rows:
    gold = parse_skills(row["skills"])

    text = (RESUME_DIR / row["file"]).read_text(encoding="utf-8")
    doc = analyzer.nlp(text)
    predicted = {skill["canonical"] for skill in extractor.extract(doc)}

    tp = predicted & gold      # нашёл, и это верно
    fp = predicted - gold      # нашёл лишнее
    fn = gold - predicted      # пропустил

    tp_total += len(tp)
    fp_total += len(fp)
    fn_total += len(fn)

    print(f"{row['file']}: верно {sorted(tp)} | лишнее {sorted(fp)} | пропущено {sorted(fn)}")

precision = tp_total / (tp_total + fp_total) if tp_total + fp_total else 0.0
recall = tp_total / (tp_total + fn_total) if tp_total + fn_total else 0.0
f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0

print(f"\nВерно найдено (TP): {tp_total}, лишнее (FP): {fp_total}, пропущено (FN): {fn_total}")
print(f"Precision: {precision:.2f}")
print(f"Recall:    {recall:.2f}")
print(f"F1:        {f1:.2f}")