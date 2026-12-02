from pathlib import Path
import pandas as pd

DATA_DIR = Path(r"C:\Users\hdfsh\Desktop\Education\ГПО\data_raw\inid")
OUTPUT = DATA_DIR / "it_cv.csv"

COLUMNS = [
    "id_cv", "id_candidate", "position_name", "industry_code",
    "profession_code", "skills", "additional_skills", "other_info",
    "experience", "date_last_updated",
]

# "1с" — с русской "с", "1c" — с латинской: в резюме встречаются оба варианта
IT_PATTERN = (
    r"программист|разработчик|developer|python|java|1с|1c|frontend|backend"
    r"|веб|web|тестировщик|devops|системн\w* администратор|администратор баз|аналитик"
)

reader = pd.read_csv(
    DATA_DIR / "curricula_vitae.csv",
    sep=";",
    usecols=COLUMNS,
    dtype=str,
    chunksize=200_000,
    encoding="utf-8",
)

parts = []
total = 0
it_total = 0

for chunk in reader:
    total += len(chunk)
    it_chunk = chunk[chunk["industry_code"] == "InformationTechnology"]
    parts.append(it_chunk)
    it_total += len(it_chunk)
    print(f"Прочитано {total:,} резюме, из них IT: {it_total:,}")

it = pd.concat(parts, ignore_index=True)

it["position_match"] = it["position_name"].str.contains(
    IT_PATTERN, case=False, na=False, regex=True
)
it["has_skills"] = it["skills"].fillna("").str.len() > 30

print("\nВсего резюме в сфере IT:", len(it))
print("Должность похожа на IT-специалиста:", it["position_match"].sum())
print("Из них с заполненными навыками:", (it["position_match"] & it["has_skills"]).sum())
print("Уникальных соискателей:", it["id_candidate"].nunique())

print("\n40 самых частых желаемых должностей в сфере IT:")
print(it["position_name"].value_counts().head(40).to_string())

it.to_csv(OUTPUT, sep=";", index=False, encoding="utf-8")
print(f"\nСохранено в {OUTPUT}")