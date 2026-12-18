"""SQLite persistence with a small dataclass repository."""
from contextlib import closing
from dataclasses import dataclass
from io import StringIO
import json
import os
import sqlite3
import pandas as pd
from backend.services.data import ROOT

@dataclass
class Dataset:
    id: str
    name: str
    csv: str
    report: str

def connect():
    return sqlite3.connect(os.environ.get("SUPPLY_DB", str(ROOT / "data/app.db")))

def init():
    with closing(connect()) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS datasets (id TEXT PRIMARY KEY, name TEXT NOT NULL, csv TEXT NOT NULL, report TEXT NOT NULL)")
        db.execute("CREATE TABLE IF NOT EXISTS workspace (id INTEGER PRIMARY KEY CHECK(id=1), dataset_id TEXT NOT NULL, result TEXT)")

def activate(key):
    with closing(connect()) as db, db:
        db.execute("INSERT OR REPLACE INTO workspace VALUES (1, ?, NULL)", (key,))

def save_result(key, result):
    with closing(connect()) as db, db:
        db.execute("UPDATE workspace SET result = ? WHERE id = 1 AND dataset_id = ?",
                   (json.dumps(result, allow_nan=False), key))

def workspace():
    with closing(connect()) as db:
        row = db.execute("SELECT d.id, d.name, w.result FROM workspace w JOIN datasets d ON d.id=w.dataset_id WHERE w.id=1").fetchone()
    return (row[0], row[1], json.loads(row[2]) if row[2] else None) if row else None

def save(key, name, frame, report):
    row = Dataset(key, name, frame.to_csv(index=False), json.dumps(report))
    with closing(connect()) as db, db:
        db.execute("INSERT INTO datasets VALUES (?, ?, ?, ?)", (row.id, row.name, row.csv, row.report))

def load(key):
    with closing(connect()) as db:
        row = db.execute("SELECT id, name, csv, report FROM datasets WHERE id = ?", (key,)).fetchone()
    if row is None:
        raise KeyError(key)
    record = Dataset(*row)
    return pd.read_csv(StringIO(record.csv), dtype={"product_id": str, "supplier_id": str},
                       parse_dates=["date"]), json.loads(record.report)
