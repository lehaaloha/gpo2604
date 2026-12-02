from pathlib import Path
import pandas as pd

DATA_DIR = Path(r"C:\Users\hdfsh\Desktop\Education\ГПО\data_raw\inid")

for name in ["curricula_vitae.csv", "workexp.csv"]:
    df = pd.read_csv(DATA_DIR / name, sep=";", nrows=3, encoding="utf-8")
    print(f"\n===== {name} =====")
    print([repr(col) for col in df.columns])
    print(df.T)

industries = pd.read_csv(DATA_DIR / "industries.csv", sep=";", encoding="utf-8")
print("\n===== industries.csv =====")
print(industries[["industry_code", "industry_name"]].to_string())