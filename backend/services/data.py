from io import BytesIO
from pathlib import Path
import pandas as pd
from backend.services import schema

ROOT = Path(__file__).resolve().parents[2]
REQUIRED = ["date", "product_id", "demand"]

def read_table(data: bytes, filename: str):
    if filename.lower().endswith(".csv"):
        frame = pd.read_csv(BytesIO(data), dtype=str, keep_default_na=True)
    elif filename.lower().endswith(".xlsx"):
        frame = pd.read_excel(BytesIO(data), dtype=str)
    else:
        raise ValueError("Upload a CSV or XLSX file.")
    if frame.empty:
        raise ValueError("Dataset has no rows.")
    return frame

def parse(data: bytes, filename: str, mapping=None):
    raw = read_table(data, filename)
    detected = schema.inspect(raw)
    mapping = detected["mapping"] if mapping is None else mapping
    frame, warnings = schema.apply_mapping(raw, mapping)
    frame, report = clean(frame)
    report.update({"mapping": mapping, "inspection": detected, "warnings": warnings})
    return frame, report

def clean(frame):
    frame = frame.copy()
    missing = set(REQUIRED) - set(frame.columns)
    if missing:
        raise ValueError("Missing columns: " + ", ".join(sorted(missing)))
    original = len(frame)
    nulls = int(frame[REQUIRED].isna().sum().sum())
    frame["date"] = pd.to_datetime(frame["date"], errors="coerce", format="mixed")
    frame["demand"] = pd.to_numeric(frame["demand"], errors="coerce")
    frame = frame.dropna(subset=REQUIRED)
    frame = frame[(frame.demand >= 0) & frame.demand.map(lambda x: float(x) < float("inf"))]
    frame["date"] = frame.date.dt.normalize()
    frame["product_id"] = frame.product_id.astype(str).str.strip()
    frame = frame[frame.product_id != ""]
    if "category" not in frame:
        frame["category"] = "Uncategorized"
    frame["category"] = frame.category.fillna("Uncategorized").astype(str)
    columns = [c for c in schema.ROLES if c in frame.columns]
    frame = frame[columns]
    duplicates = int(frame.duplicated().sum())
    frame = frame.drop_duplicates().sort_values(["date", "product_id"])
    if frame.empty:
        raise ValueError("No valid records remain.")
    counts = frame.groupby("product_id").date.agg(["min", "max", "nunique"])
    missing_days = ((counts["max"] - counts["min"]).dt.days + 1 - counts["nunique"]).sum()
    return frame, {"input_rows": original, "missing_required_cells": nulls,
                   "duplicates_removed": duplicates, "removed_rows": original-len(frame),
                   "missing_product_days": int(missing_days),
                   "repeated_product_dates": int(frame.duplicated(["product_id","date"]).sum())}

def sample():
    return parse((ROOT / "data/sample.csv").read_bytes(), "sample.csv")

def overview(frame):
    def grouped(keys):
        return frame.groupby(keys, as_index=False).demand.sum().to_dict("records")
    daily = frame.groupby("date").demand.sum()
    threshold = frame.demand.quantile(.99)
    return {"stats": {"rows": len(frame), "products": int(frame.product_id.nunique()),
            "demand": float(frame.demand.sum()), "start": str(frame.date.min().date()),
            "end": str(frame.date.max().date()), "outliers": int((frame.demand > threshold).sum())},
            "trend": [{"date": str(d.date()), "demand": float(v)} for d,v in daily.items()],
            "products": sorted(grouped("product_id"), key=lambda x: -x["demand"])[:30],
            "categories": grouped("category"),
            "preview": frame.head(20).assign(date=lambda f: f.date.dt.strftime("%Y-%m-%d")).to_dict("records"),
            "weekly": [{"week": str(d.date()), "demand": float(v)} for d,v in daily.resample("W").sum().items()],
            "monthly": [{"month": str(d.date()), "demand": float(v)} for d,v in daily.resample("MS").sum().items()]}

