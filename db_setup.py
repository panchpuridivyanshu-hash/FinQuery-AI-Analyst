from pathlib import Path
import sqlite3

import pandas as pd


BASE_DIR = Path(__file__).resolve().parent
CSV_FILE = BASE_DIR / "expenses.csv"
DB_FILE = BASE_DIR / "finance.db"
REQUIRED_COLUMNS = {"date", "description", "category", "amount"}


def setup_database():
    if not CSV_FILE.exists():
        print(f"Error: {CSV_FILE.name} was not found in {BASE_DIR}")
        return False

    try:
        df = pd.read_csv(CSV_FILE)
        missing = REQUIRED_COLUMNS.difference(df.columns)
        if missing:
            print(f"Error: missing columns in CSV: {', '.join(sorted(missing))}")
            return False

        df["date"] = pd.to_datetime(df["date"], dayfirst=True, errors="coerce").dt.strftime("%d-%m-%Y")
        df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
        df = df.dropna(subset=["date", "amount", "category"])

        with sqlite3.connect(DB_FILE) as conn:
            df.to_sql("transactions", conn, if_exists="replace", index=False)

        print(f"Success: {DB_FILE.name} created with {len(df)} records.")
        return True
    except Exception as exc:
        print(f"Error while creating database: {exc}")
        return False


if __name__ == "__main__":
    setup_database()
