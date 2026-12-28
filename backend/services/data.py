from io import BytesIO
from pathlib import Path
import csv
import pandas as pd
from backend.services import schema, quality

ROOT = Path(__file__).resolve().parents[2]
REQUIRED = ["date", "product_id", "demand"]

def read_table(data: bytes, filename: str):
    source = {"filename": filename}
    if filename.lower().endswith(".csv"):
        try:
            try:
                delimiter = csv.Sniffer().sniff(data[:8192].decode("utf-8-sig"), delimiters=",;\t|").delimiter
            except (csv.Error, UnicodeDecodeError):
                delimiter = ","
            frame = pd.read_csv(BytesIO(data), sep=delimiter, dtype=str, keep_default_na=True)
        except pd.errors.EmptyDataError as exc:
            raise ValueError("The CSV is empty. Include a header row and at least one data row.") from exc
    elif filename.lower().endswith(".xlsx"):
        # Workbooks often begin with a cover sheet or a title above the table.
        with pd.ExcelFile(BytesIO(data)) as workbook:
            best = None
            aliases = {alias for spec in schema.ROLES.values() for alias in spec["aliases"]}
            aliases.update(alias for values in schema.EXTRA_ALIASES.values() for alias in values)
            for sheet in workbook.sheet_names:
                preview = pd.read_excel(workbook, sheet_name=sheet, header=None, nrows=20, dtype=str)
                for index, row in preview.iterrows():
                    names = [schema.normalize(v) for v in row.dropna()]
                    matches = len(set(names) & aliases)
                    if len(names) < 2:
                        continue
                    score = (matches, -index)
                    if best is None or score > best[0]:
                        best = (score, sheet, index)
            if best and best[0][0] >= 2:
                _, sheet, header = best
            else:
                sheet, header = workbook.sheet_names[0], 0
            frame = pd.read_excel(workbook, sheet_name=sheet, header=header, dtype=str)
            source.update({"sheet": sheet, "header_row": int(header) + 1})
    else:
        raise ValueError("Upload a CSV or XLSX file.")
    if frame.empty:
        raise ValueError("No data rows were found. Include a header row and at least one record. For Excel, check that the data is on a worksheet with headers.")
    frame.attrs["source"] = source
    return frame

def parse(data: bytes, filename: str, mapping=None):
    raw = read_table(data, filename)
    detected = schema.inspect(raw)
    mapping = detected["mapping"] if mapping is None else mapping
    frame, warnings = schema.apply_mapping(raw, mapping)
    frame, report = clean(frame, raw.duplicated())
    report.update({"mapping": mapping, "inspection": detected, "warnings": warnings})
    return frame, report

def clean(frame, duplicate_mask=None):
    frame = frame.copy()
    missing = set(REQUIRED) - set(frame.columns)
    if missing:
        raise ValueError("Missing columns: " + ", ".join(sorted(missing)))
    original = len(frame)
    nulls = int(frame[REQUIRED].isna().sum().sum())
    quantities = pd.to_numeric(frame["demand"], errors="coerce")
    negative = int((quantities < 0).sum())
    excluded = pd.Series(False, index=frame.index)
    for col in ("transaction_status","transaction_type"):
        if col in frame:
            excluded |= frame[col].astype(str).str.strip().str.lower().isin(
                ["cancelled","canceled","cancellation","return","returned","refund","refunded"])
    excluded_count = int(excluded.sum())
    dates = pd.to_datetime(frame["date"], errors="coerce", format="mixed")
    source_missing = {c:int(v) for c,v in frame[REQUIRED].isna().sum().items()}
    duplicate_mask = frame.duplicated() if duplicate_mask is None else duplicate_mask
    source_duplicates = int(duplicate_mask.sum())
    invalid_dates = int(dates.isna().sum())
    invalid_quantities = int((quantities.isna() | ~quantities.map(lambda x: pd.notna(x) and float("-inf") < x < float("inf"))).sum())
    adjustments = quality.adjustments(frame, dates, quantities, excluded)
    duplicates = int((duplicate_mask & ~excluded).sum())
    frame = frame[~excluded & ~duplicate_mask].copy()
    frame["date"] = pd.to_datetime(frame["date"], errors="coerce", format="mixed")
    frame["demand"] = pd.to_numeric(frame["demand"], errors="coerce")
    frame = frame.dropna(subset=REQUIRED)
    frame = frame[(frame.demand >= 0) & frame.demand.map(lambda x: float(x) < float("inf"))]
    frame["date"] = frame.date.dt.normalize()
    frame["product_id"] = frame.product_id.astype(str).str.strip()
    frame = frame[frame.product_id != ""]
    # A warehouse/store is a distinct forecasting series. Keep it in the internal
    # product key so the forecast and stock recommendation stay location-specific.
    location_count = 0
    if "location_id" in frame:
        frame["location_id"] = frame.location_id.fillna("Unknown location").astype(str).str.strip()
        frame["location_id"] = frame.location_id.replace("", "Unknown location")
        location_count = int(frame.location_id.nunique())
        frame["product_id"] = frame["product_id"] + " / " + frame["location_id"]
    if "category" not in frame:
        frame["category"] = "Uncategorized"
    frame["category"] = frame.category.fillna("Uncategorized").astype(str)
    columns = [c for c in schema.ROLES if c in frame.columns]
    frame = frame[columns]
    input_mapped_rows = len(frame)
    # Transaction-level files often contain several rows per product and day.
    # Sum actual demand; only retain stock snapshots that agree within the day.
    conflicting_snapshots = {}
    if frame.duplicated(["date", "product_id"]).any():
        snapshot_fields = {"inventory_on_hand", "incoming_orders", "backorders", "available_inventory"}
        for column in snapshot_fields.intersection(frame.columns):
            counts = frame.groupby(["date", "product_id"])[column].nunique(dropna=True)
            conflicting_snapshots[column] = int((counts > 1).sum())
        aggregations = {}
        for column in frame.columns:
            if column in {"date", "product_id"}:
                continue
            if column == "demand":
                aggregations[column] = "sum"
            elif column in snapshot_fields:
                aggregations[column] = lambda values: values.dropna().iloc[0] if values.nunique(dropna=True) == 1 else None
            else:
                aggregations[column] = lambda values: values.dropna().iloc[0] if values.notna().any() else None
        frame = frame.groupby(["date", "product_id"], as_index=False, sort=False).agg(aggregations)
    rolled_up_rows = input_mapped_rows - len(frame)
    frame = frame.sort_values(["date", "product_id"])
    if frame.empty:
        raise ValueError("No valid records remain.")
    counts = frame.groupby("product_id").date.agg(["min", "max", "nunique"])
    missing_days = ((counts["max"] - counts["min"]).dt.days + 1 - counts["nunique"]).sum()
    return frame, {"input_rows": original, "mapped_rows": input_mapped_rows,
                   "rolled_up_rows": rolled_up_rows, "location_count": location_count,
                   "conflicting_inventory_snapshots": conflicting_snapshots,
                   "missing_required_cells": nulls,
                   "duplicates_removed": duplicates, "removed_rows": original-len(frame),
                   "negative_quantity_rows": negative, "cancelled_or_return_rows": excluded_count,
                   "missing_product_days": int(missing_days),
                   "repeated_product_dates": int(frame.duplicated(["product_id","date"]).sum()),
                   "quality": {"date_start":str(frame.date.min().date()), "date_end":str(frame.date.max().date()),
                               "products":quality.product_quality(frame), "adjustments":adjustments,
                               "missing_required_by_column":source_missing,
                               "source_duplicates":source_duplicates, "invalid_dates":invalid_dates,
                               "invalid_quantities":invalid_quantities,
                               "cancelled_or_return_rows":excluded_count,
                               "negative_rows":negative}}

def sample():
    return parse((ROOT / "data/sample.csv").read_bytes(), "sample.csv")

def overview(frame):
    def grouped(keys):
        return frame.groupby(keys, as_index=False).demand.sum().to_dict("records")
    daily = frame.groupby("date").demand.sum()
    threshold = frame.demand.quantile(.99)
    preview = frame.head(20).assign(date=lambda f: f.date.dt.strftime("%Y-%m-%d"))
    preview = preview.astype(object).where(pd.notna(preview), None)
    return {"stats": {"rows": len(frame), "products": int(frame.product_id.nunique()),
            "demand": float(frame.demand.sum()), "start": str(frame.date.min().date()),
            "end": str(frame.date.max().date()), "outliers": int((frame.demand > threshold).sum())},
            "trend": [{"date": str(d.date()), "demand": float(v)} for d,v in daily.items()],
            "products": sorted(grouped("product_id"), key=lambda x: -x["demand"])[:30],
            "categories": grouped("category"),
            "preview": preview.to_dict("records"),
            "weekly": [{"week": str(d.date()), "demand": float(v)} for d,v in daily.resample("W").sum().items()],
            "monthly": [{"month": str(d.date()), "demand": float(v)} for d,v in daily.resample("MS").sum().items()]}

