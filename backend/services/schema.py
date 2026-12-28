"""Infer planning fields and safe row preparation from uploaded datasets."""
import re
import pandas as pd

ROLES = {
    "date": {"group": "Identification", "required": True, "aliases": ["date"]},
    "product_id": {"group": "Identification", "required": True, "aliases": ["product_id"]},
    "location_id": {"group": "Identification", "required": False, "aliases": ["location_id"]},
    "demand": {"group": "Forecasting target", "required": True, "aliases": ["demand", "units_sold"]},
    "category": {"group": "Descriptive attributes", "required": False, "aliases": ["category"]},
    "supplier_id": {"group": "Descriptive attributes", "required": False, "aliases": ["supplier_id"]},
    "unit_price": {"group": "Potential forecasting features", "required": False, "aliases": ["unit_price"]},
    **{key: {"group": "Transaction handling", "required": False, "aliases": [key]} for key in
       ["transaction_id", "transaction_status", "transaction_type"]},
    **{key: {"group": "Inventory inputs", "required": False, "aliases": [key]} for key in
       ["inventory_on_hand", "lead_time_days", "ordering_cost", "holding_cost_per_unit_year",
        "incoming_orders", "backorders", "available_inventory", "unit_cost"]}
}
NUMERIC = {"demand", "unit_price", "inventory_on_hand", "lead_time_days", "ordering_cost",
           "holding_cost_per_unit_year", "incoming_orders", "backorders", "available_inventory", "unit_cost"}

def normalize(name):
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", str(name).strip())
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")

EXTRA_ALIASES = {
    "date": ["order_date", "sales_date", "sale_date", "transaction_date", "date_of_sale", "ds", "day", "timestamp", "order_timestamp"],
    "product_id": ["sku", "sku_id", "sku_code", "item_id", "item_code", "product_code", "stock_code", "product", "item",
                   "material_number", "material_id", "article_id", "stock_keeping_unit", "product_name", "item_name"],
    "location_id": ["warehouse", "warehouse_id", "warehouse_name", "location", "store", "store_id", "branch", "site", "distribution_center", "fulfillment_center"],
    "demand": ["demand_units", "units_demanded", "sales_quantity", "quantity_sold", "qty_sold", "sales_qty", "units_shipped", "sold_units", "sales_units", "quantity", "qty", "volume", "sales"],
    "category": ["product_category", "item_category", "department", "segment"],
    "supplier_id": ["supplier", "vendor", "vendor_id"],
    "unit_price": ["selling_price", "selling_price_inr", "price", "price_per_unit"],
    "inventory_on_hand": ["stock_on_hand", "on_hand", "stock_level", "stock", "current_stock", "closing_stock", "closing_stock_units", "ending_inventory", "ending_stock", "inventory_units"],
    "lead_time_days": ["lead_days", "supplier_lead_time", "lead_time"],
    "ordering_cost": ["order_cost", "cost_per_order"],
    "holding_cost_per_unit_year": ["annual_holding_cost", "holding_cost"],
    "incoming_orders": ["on_order", "incoming_stock", "open_purchase_orders"],
    "backorders": ["back_orders"], "available_inventory": ["available_stock"],
    "unit_cost": ["cost_per_unit", "unit_cost_inr"],
    "transaction_id": ["order_id", "invoice_id", "invoice_no"],
    "transaction_status": ["order_status", "status"], "transaction_type": ["order_type"]
}
FORECAST_WORDS = ("forecast", "predicted", "projection", "baseline", "plan")

def profile_column(series):
    values = series.dropna().astype(str).str.strip()
    values = values[values != ""].head(200)
    if values.empty:
        return {"numeric_ratio": 0, "date_ratio": 0}
    numeric = pd.to_numeric(values, errors="coerce").notna().mean()
    date_like = values.str.contains(r"[-/]|[A-Za-z]{3}", regex=True)
    dates = pd.to_datetime(values.where(date_like), errors="coerce", format="mixed")
    return {"numeric_ratio": float(numeric), "date_ratio": float(dates.notna().mean())}

def _is_forecast_column(name):
    return any(word in name for word in FORECAST_WORDS)

def inspect(frame):
    columns = list(frame.columns)
    mapping, warnings, suggestions = {}, [], {}
    profiles = {c: profile_column(frame[c]) for c in columns}
    for role, spec in ROLES.items():
        aliases = {normalize(a) for a in spec["aliases"] + EXTRA_ALIASES.get(role, [])}
        candidates = []
        for column in columns:
            name, profile = normalize(column), profiles[column]
            if role == "demand" and _is_forecast_column(name):
                continue
            if name in aliases:
                reason = "Column name recognized"
                score = 100 if name in {normalize(a) for a in spec["aliases"]} else 94
                if role == "date" and profile["date_ratio"] < .5:
                    reason, score = "Name matches, but values need date review", 60
                elif role in NUMERIC and profile["numeric_ratio"] < .8:
                    reason, score = "Name matches, but values need number review", 60
                elif role == "demand" and name in {"sales", "quantity", "qty", "volume"}:
                    reason, score = "Likely demand quantity; verify units", 72
            elif role == "date" and profile["date_ratio"] >= .9:
                reason, score = "Values look like dates", 50
            elif role == "demand" and name in {"units", "sales_amount"} and profile["numeric_ratio"] >= .9:
                reason, score = "Numeric measure; confirm it is units sold", 55
            elif role == "product_id" and name in {"code", "id", "identifier", "reference", "material", "article"}:
                reason, score = "Identifier-like name; confirm it identifies a product", 55
            else:
                continue
            candidates.append({"column": column, "score": score, "reason": reason})
        candidates.sort(key=lambda item: -item["score"])
        suggestions[role] = candidates[:5]
        strong = [item for item in candidates if item["score"] >= 90]
        strongest = max((item["score"] for item in strong), default=0)
        top_matches = [item for item in strong if item["score"] == strongest]
        if len(top_matches) == 1:
            mapping[role] = top_matches[0]["column"]
        elif len(strong) == 1:
            mapping[role] = strong[0]["column"]
        elif len(strong) > 1:
            mapping[role] = None
            warnings.append(f"More than one column could be {role}; choose the right one.")
        else:
            mapping[role] = None

    if mapping.get("demand") is None:
        possible = [c for c in columns if _is_forecast_column(normalize(c))]
        if possible:
            warnings.append("Forecast or baseline columns were excluded. Choose a historical actual-demand column.")

    duplicate_pairs = 0
    location_values = []
    if mapping.get("date") and mapping.get("product_id"):
        dates = pd.to_datetime(frame[mapping["date"]], errors="coerce", format="mixed").dt.normalize()
        keys = pd.DataFrame({"date": dates, "product": frame[mapping["product_id"]].astype(str)})
        duplicate_pairs = int(keys.duplicated(["date", "product"], keep=False).sum())
        if mapping.get("location_id"):
            location_values = sorted(frame[mapping["location_id"]].dropna().astype(str).unique().tolist())[:20]

    stats = [{"name": c, "missing": int(frame[c].isna().sum()),
              "examples": [str(v) for v in frame[c].dropna().head(3)]} for c in columns]
    missing_required = [r for r, spec in ROLES.items() if spec["required"] and not mapping.get(r)]
    return {"columns": columns, "rows": len(frame), "column_count": len(columns),
            "duplicates": int(frame.duplicated().sum()), "column_stats": stats,
            "mapping": mapping, "roles": ROLES, "warnings": warnings,
            "suggestions": suggestions,
            "preparation": {"duplicate_product_date_rows": duplicate_pairs,
                            "location_column": mapping.get("location_id"),
                            "locations": location_values,
                            "strategy": "separate_by_location" if mapping.get("location_id") and location_values else "combine_same_product_day",
                            "will_roll_up": duplicate_pairs > 0},
            "review_required": bool(missing_required or any("More than one column" in w for w in warnings)),
            "source": frame.attrs.get("source", {})}

def apply_mapping(frame, mapping):
    unknown = set(mapping) - set(ROLES)
    if unknown:
        raise ValueError("Unknown roles: " + ", ".join(sorted(unknown)))
    selected = [v for v in mapping.values() if v]
    if len(selected) != len(set(selected)):
        raise ValueError("A source column can only be assigned once.")
    if set(selected) - set(frame.columns):
        raise ValueError("Mapped column does not exist.")
    missing = [r for r, spec in ROLES.items() if spec["required"] and not mapping.get(r)]
    if missing:
        raise ValueError("Select required fields: " + ", ".join(missing))
    result = frame[[v for v in mapping.values() if v]].rename(columns={v: k for k, v in mapping.items() if v})
    warnings = []
    for col in NUMERIC.intersection(result.columns):
        values = pd.to_numeric(result[col], errors="coerce")
        invalid = values.isna() | (values < 0) | (values == float("inf"))
        if col in {"lead_time_days", "ordering_cost", "holding_cost_per_unit_year"}:
            invalid |= values == 0
        if col != "demand":
            if invalid.any():
                warnings.append(f"{col}: {int(invalid.sum())} missing or invalid values will be treated as unknown.")
            result[col] = values.mask(invalid)
    return result, warnings
