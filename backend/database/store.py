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
    if os.environ.get("DATABASE_URL"):
        import psycopg
        return PostgresConnection(psycopg.connect(os.environ["DATABASE_URL"]))
    return sqlite3.connect(os.environ.get("SUPPLY_DB", str(ROOT / "data/app.db")))

class PostgresConnection:
    """Translate the repository's small set of SQLite upserts for PostgreSQL."""
    def __init__(self, connection):
        self.connection = connection

    def execute(self, sql, args=()):
        if sql.startswith("INSERT OR IGNORE INTO"):
            sql = sql.replace("INSERT OR IGNORE INTO", "INSERT INTO", 1) + " ON CONFLICT DO NOTHING"
        elif sql.startswith("INSERT OR REPLACE INTO"):
            sql = sql.replace("INSERT OR REPLACE INTO", "INSERT INTO", 1)
            table = sql.split()[2]
            updates = {
                "workspace": "(id) DO UPDATE SET dataset_id=EXCLUDED.dataset_id, result=EXCLUDED.result",
                "dataset_runs": "(dataset_id) DO UPDATE SET result=EXCLUDED.result",
                "model_artifacts": "(dataset_id, product_id) DO UPDATE SET id=EXCLUDED.id, metadata=EXCLUDED.metadata, artifact=EXCLUDED.artifact"
            }
            sql += " ON CONFLICT " + updates[table]
        return self.connection.execute(sql.replace("d.rowid", "d.name").replace("?", "%s"), args)

    def __enter__(self):
        self.connection.__enter__()
        return self

    def __exit__(self, *args):
        return self.connection.__exit__(*args)

    def close(self):
        self.connection.close()

def init():
    with closing(connect()) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS datasets (id TEXT PRIMARY KEY, name TEXT NOT NULL, csv TEXT NOT NULL, report TEXT NOT NULL)")
        db.execute("CREATE TABLE IF NOT EXISTS workspace (id INTEGER PRIMARY KEY CHECK(id=1), dataset_id TEXT NOT NULL, result TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS model_artifacts (id TEXT PRIMARY KEY, dataset_id TEXT NOT NULL, product_id TEXT NOT NULL, metadata TEXT NOT NULL, artifact TEXT NOT NULL, UNIQUE(dataset_id, product_id))")
        db.execute("CREATE TABLE IF NOT EXISTS model_revisions (id TEXT PRIMARY KEY, dataset_id TEXT NOT NULL, product_id TEXT NOT NULL, revision INTEGER NOT NULL, metadata TEXT NOT NULL, artifact TEXT NOT NULL, UNIQUE(dataset_id, product_id, revision))")
        db.execute("CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, fingerprint TEXT UNIQUE NOT NULL, status TEXT NOT NULL, request TEXT NOT NULL, result TEXT, error TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS dataset_runs (dataset_id TEXT PRIMARY KEY, result TEXT NOT NULL)")
        db.execute("INSERT OR IGNORE INTO dataset_runs SELECT dataset_id, result FROM workspace WHERE result IS NOT NULL")
        db.execute("UPDATE jobs SET status='failed', error='Server restarted before completion' WHERE status IN ('queued','running')")

def save_model(key, dataset, product, metadata, artifact):
    with closing(connect()) as db, db:
        db.execute("INSERT OR IGNORE INTO model_revisions VALUES (?, ?, ?, 2, ?, ?)",
                   (key, dataset, product, json.dumps(metadata, allow_nan=False), json.dumps(artifact, allow_nan=False)))
        return db.execute("SELECT id FROM model_revisions WHERE dataset_id=? AND product_id=? AND revision=2",
                          (dataset, product)).fetchone()[0]

def model_for(dataset, product):
    with closing(connect()) as db:
        row = db.execute("SELECT id, metadata, artifact FROM model_revisions WHERE dataset_id=? AND product_id=? AND revision=2",
                         (dataset, product)).fetchone()
    return (row[0], json.loads(row[1]), json.loads(row[2])) if row else None

def get_model(key):
    with closing(connect()) as db:
        row = db.execute("SELECT metadata, artifact FROM model_revisions WHERE id=?", (key,)).fetchone()
        if not row:
            row = db.execute("SELECT metadata, artifact FROM model_artifacts WHERE id=?", (key,)).fetchone()
    if not row:
        raise KeyError(key)
    return json.loads(row[0]), json.loads(row[1])

def create_job(key, fingerprint, request):
    with closing(connect()) as db, db:
        db.execute("INSERT OR IGNORE INTO jobs VALUES (?, ?, 'queued', ?, NULL, NULL)",
                   (key, fingerprint, json.dumps(request)))
        row = db.execute("SELECT id, status FROM jobs WHERE fingerprint=?", (fingerprint,)).fetchone()
        if row[1] == "failed":
            db.execute("UPDATE jobs SET status='queued', error=NULL, result=NULL WHERE id=? AND status='failed'", (row[0],))
            return row[0], True
        return row[0], row[0] == key

def update_job(key, status, result=None, error=None):
    with closing(connect()) as db, db:
        db.execute("UPDATE jobs SET status=?, result=?, error=? WHERE id=?",
                   (status, json.dumps(result, allow_nan=False) if result is not None else None, error, key))

def get_job(key):
    with closing(connect()) as db:
        row = db.execute("SELECT id, status, result, error FROM jobs WHERE id=?", (key,)).fetchone()
    if not row:
        raise KeyError(key)
    return {"id":row[0], "status":row[1], "result":json.loads(row[2]) if row[2] else None, "error":row[3]}

def activate(key):
    with closing(connect()) as db, db:
        db.execute("INSERT OR REPLACE INTO workspace VALUES (1, ?, (SELECT result FROM dataset_runs WHERE dataset_id=?))", (key,key))

def save_result(key, result):
    with closing(connect()) as db, db:
        payload = json.dumps(result, allow_nan=False)
        db.execute("INSERT OR REPLACE INTO dataset_runs VALUES (?, ?)", (key,payload))
        db.execute("UPDATE workspace SET result = ? WHERE id = 1 AND dataset_id = ?",
                   (payload, key))

def list_datasets():
    with closing(connect()) as db:
        return [{"id":r[0],"name":r[1],"has_result":bool(r[2])} for r in db.execute(
            "SELECT d.id,d.name,r.result IS NOT NULL FROM datasets d LEFT JOIN dataset_runs r ON r.dataset_id=d.id ORDER BY d.rowid DESC")]

def get_result(key):
    with closing(connect()) as db:
        row = db.execute("SELECT result FROM dataset_runs WHERE dataset_id=?", (key,)).fetchone()
    return json.loads(row[0]) if row else None

def workspace():
    with closing(connect()) as db:
        row = db.execute("SELECT d.id, d.name, w.result FROM workspace w JOIN datasets d ON d.id=w.dataset_id WHERE w.id=1").fetchone()
    return (row[0], row[1], json.loads(row[2]) if row[2] else None) if row else None

def save(key, name, frame, report):
    row = Dataset(key, name, frame.to_csv(index=False), json.dumps(report))
    with closing(connect()) as db, db:
        db.execute("INSERT INTO datasets VALUES (?, ?, ?, ?)", (row.id, row.name, row.csv, row.report))

def save_active(key, name, frame, report):
    row = Dataset(key, name, frame.to_csv(index=False), json.dumps(report, allow_nan=False))
    with closing(connect()) as db, db:
        db.execute("INSERT INTO datasets VALUES (?, ?, ?, ?)", (row.id, row.name, row.csv, row.report))
        db.execute("INSERT OR REPLACE INTO workspace VALUES (1, ?, NULL)", (key,))

def load(key):
    with closing(connect()) as db:
        row = db.execute("SELECT id, name, csv, report FROM datasets WHERE id = ?", (key,)).fetchone()
    if row is None:
        raise KeyError(key)
    record = Dataset(*row)
    return pd.read_csv(StringIO(record.csv), dtype={"product_id": str, "supplier_id": str},
                       parse_dates=["date"]), json.loads(record.report)
