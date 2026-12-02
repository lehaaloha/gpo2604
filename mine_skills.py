from pathlib import Path
from collections import Counter
import re
import pandas as pd

DATA_DIR = Path(r"C:\Users\hdfsh\Desktop\Education\ГПО\data_raw\inid")
TEST_INDEX = DATA_DIR / "sample_resumes" / "sample_index.csv"
OUTPUT = DATA_DIR / "skill_candidates.csv"

# Цепочка латинских слов через пробел: "ms sql server", "active directory", ".net"
PHRASE = re.compile(r"\.?[a-z][a-z0-9+#]*(?: \.?[a-z][a-z0-9+#]*)*")
# 1С с русской или латинской буквой, с пробелом или без
ONE_C = re.compile(r"\b1 ?[сc]\b")

# 1. Те же резюме, что при отборе тестовой выборки
it = pd.read_csv(DATA_DIR / "it_cv.csv", sep=";", dtype=str)
it = it[(it["position_match"] == "True") & (it["has_skills"] == "True")]
it = it.sort_values("date_last_updated", na_position="first")
it = it.drop_duplicates(subset="id_cv", keep="last")
it = it.drop_duplicates(subset="id_candidate", keep="last")

# 2. Исключаем людей из тестовой выборки
test = pd.read_csv(TEST_INDEX, sep=";", dtype=str)
dev = it[~it["id_candidate"].isin(test["id_candidate"])]
print("Всего резюме:", len(it), "| dev-выборка без тестовых:", len(dev))

# 3. В скольких резюме встречается каждое слово и каждая пара слов
unigrams = Counter()
bigrams = Counter()
one_c_count = 0

texts = dev["skills"].fillna("") + " " + dev["other_info"].fillna("")

for text in texts:
    text = text.lower()
    words_in_doc = set()
    pairs_in_doc = set()

    for phrase in PHRASE.findall(text):
        words = phrase.split()
        words_in_doc.update(words)
        pairs_in_doc.update(" ".join(pair) for pair in zip(words, words[1:]))

    unigrams.update(words_in_doc)
    bigrams.update(pairs_in_doc)

    if ONE_C.search(text):
        one_c_count += 1

n = len(dev)
print(f"\nРезюме с упоминанием 1С: {one_c_count} ({one_c_count / n:.1%})")

print("\n100 самых частых латинских слов (в скольких резюме):")
for word, count in unigrams.most_common(100):
    print(f"{count:6}  {count / n:6.1%}  {word}")

print("\n50 самых частых пар слов:")
for pair, count in bigrams.most_common(50):
    print(f"{count:6}  {count / n:6.1%}  {pair}")

# Полный список — в файл, чтобы спокойно просмотреть
rows = [(w, c, "word") for w, c in unigrams.items()] + [(p, c, "pair") for p, c in bigrams.items()]
pd.DataFrame(rows, columns=["term", "documents", "type"]) \
    .sort_values("documents", ascending=False) \
    .to_csv(OUTPUT, sep=";", index=False, encoding="utf-8")
print(f"\nПолный список сохранён в {OUTPUT}")