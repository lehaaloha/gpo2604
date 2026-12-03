from pathlib import Path
import pandas as pd
import html

DATA_DIR = Path(r"C:\Users\hdfsh\Desktop\Education\ГПО\data_raw\inid")
OUT_DIR = DATA_DIR / "sample_resumes"
SAMPLE_SIZE = 20
SEED = 42


def clean(value) -> str:
    """Пустое значение (NaN) превращает в пустую строку, остальное — в текст без пробелов по краям."""
    if pd.isna(value):
        return ""
    return html.unescape(str(value).replace("|", "\n")).strip()


# 1. IT-резюме с подходящей должностью и заполненными навыками
it = pd.read_csv(DATA_DIR / "it_cv.csv", sep=";", dtype=str)
it = it[(it["position_match"] == "True") & (it["has_skills"] == "True")]
print("Подходящих записей:", len(it))

# 2. Убираем версии: у каждого резюме оставляем самую свежую
it = it.sort_values("date_last_updated", na_position="first")
it = it.drop_duplicates(subset="id_cv", keep="last")
print("После удаления версий:", len(it))

# 3. Один человек — одно резюме
it = it.drop_duplicates(subset="id_candidate", keep="last")
print("Один соискатель — одно резюме:", len(it))

# 4. Случайная выборка (SEED делает её воспроизводимой)
sample = it.sample(n=SAMPLE_SIZE, random_state=SEED)
ids = set(sample["id_cv"])

# 5. Опыт работы только для выбранных резюме
work_columns = ["id_cv", "job_title", "demands", "achievements",
                "date_from", "date_to", "date_last_updated"]
parts = []
for chunk in pd.read_csv(DATA_DIR / "workexp.csv", sep=";", usecols=work_columns,
                         dtype=str, chunksize=500_000, encoding="utf-8"):
    parts.append(chunk[chunk["id_cv"].isin(ids)])
work = pd.concat(parts, ignore_index=True)

# у записей опыта тоже бывают версии
work = work.sort_values("date_last_updated", na_position="first")
work["year_from"] = work["date_from"].str[:4]
work = work.drop_duplicates(subset=["id_cv", "job_title", "year_from"], keep="last")
print("Записей об опыте работы для выборки:", len(work))


# 6. Собираем текст резюме с заголовками секций
def build_resume_text(cv, jobs) -> str:
    lines = [clean(cv["position_name"])]

    if len(jobs) > 0:
        lines += ["", "Опыт работы"]
        jobs = jobs.sort_values("date_from", ascending=False, na_position="last")
        for _, job in jobs.iterrows():
            date_to = clean(job["date_to"]) or "по настоящее время"
            lines.append(f"{clean(job['job_title'])}, {clean(job['date_from'])} — {date_to}")
            for field in ["demands", "achievements"]:
                text = clean(job[field])
                if text:
                    lines.append(text)

    blocks = [
        ("Навыки", cv["skills"]),
        ("О себе", cv["additional_skills"]),
        ("Дополнительно", cv["other_info"]),
    ]
    for header, value in blocks:
        text = clean(value)
        if text:
            lines += ["", header, text]

    return "\n".join(lines)


OUT_DIR.mkdir(exist_ok=True)

for number, (_, cv) in enumerate(sample.iterrows(), start=1):
    jobs = work[work["id_cv"] == cv["id_cv"]]
    text = build_resume_text(cv, jobs)
    path = OUT_DIR / f"real_{number:02d}.txt"
    path.write_text(text, encoding="utf-8")

sample.to_csv(OUT_DIR / "sample_index.csv", sep=";", index=False, encoding="utf-8")
print(f"\nСохранено {SAMPLE_SIZE} резюме в {OUT_DIR}")
print("\nДолжности в выборке:")
print(sample["position_name"].value_counts().to_string())