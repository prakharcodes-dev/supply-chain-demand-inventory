"""Dataset roles and explicit, reviewable column mappings."""
import re
import pandas as pd

ROLES = {
    "date": {"group": "Identification", "required": True, "aliases": ["date"]},
    "product_id": {"group": "Identification", "required": True, "aliases": ["product_id"]},
    "demand": {"group": "Forecasting target", "required": True, "aliases": ["units_sold", "demand"]},
    "category": {"group": "Descriptive attributes", "required": False, "aliases": ["category"]},
    "supplier_id": {"group": "Descriptive attributes", "required": False, "aliases": ["supplier_id"]},
    "unit_price": {"group": "Potential forecasting features", "required": False, "aliases": ["unit_price"]},
    **{key: {"group":"Transaction handling","required":False,"aliases":[key]} for key in
       ["transaction_id","transaction_status","transaction_type"]},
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
    "date": ["order_date", "sales_date", "sale_date", "transaction_date", "date_of_sale", "ds", "day"],
    "product_id": ["sku", "sku_id", "sku_code", "item_id", "item_code", "product_code", "stock_code", "product", "item",
                   "material_number", "material_id", "article_id", "stock_keeping_unit"],
    "demand": ["sales_quantity", "quantity_sold", "qty_sold", "sales_qty", "units_shipped", "sold_units", "sales_units"],
    "category": ["product_category", "item_category", "department", "segment"],
    "supplier_id": ["supplier", "vendor", "vendor_id"],
    "unit_price": ["selling_price", "price", "price_per_unit"],
    "inventory_on_hand": ["stock_on_hand", "on_hand", "stock_level", "stock", "current_stock"],
    "lead_time_days": ["lead_days", "supplier_lead_time", "lead_time"],
    "ordering_cost": ["order_cost", "cost_per_order"],
    "holding_cost_per_unit_year": ["annual_holding_cost", "holding_cost"],
    "incoming_orders": ["on_order", "incoming_stock"], "backorders": ["back_orders"],
    "available_inventory": ["available_stock"], "unit_cost": ["cost_per_unit"],
    "transaction_id": ["order_id", "invoice_id", "invoice_no"],
    "transaction_status": ["order_status", "status"], "transaction_type": ["order_type"]
}

def profile_column(series):
    values = series.dropna().astype(str).str.strip()
    values = values[values != ""].head(200)
    if values.empty:
        return {"numeric_ratio": 0, "date_ratio": 0}
    numeric = pd.to_numeric(values, errors="coerce").notna().mean()
    # Avoid interpreting numeric IDs or quantities as timestamps.
    date_like = values.str.contains(r"[-/]|[A-Za-z]{3}", regex=True)
    dates = pd.to_datetime(values.where(date_like), errors="coerce", format="mixed")
    return {"numeric_ratio": float(numeric), "date_ratio": float(dates.notna().mean())}

def inspect(frame):
    columns = list(frame.columns)
    mapping = {}
    warnings = []
    profiles = {c: profile_column(frame[c]) for c in columns}
    suggestions = {}
    for role, spec in ROLES.items():
        aliases = set(spec["aliases"] + EXTRA_ALIASES.get(role, []))
        candidates = []
        for column in columns:
            name, profile = normalize(column), profiles[column]
            if name in aliases:
                reason = "Recognized column name"
                score = 100 if name in spec["aliases"] else 90
                if role == "date" and profile["date_ratio"] < .5:
                    reason, score = "Name matches, but values need date review", 60
                elif role in NUMERIC and profile["numeric_ratio"] < .5:
                    reason, score = "Name matches, but values need number review", 60
            elif any(("_" + alias + "_") in ("_" + name + "_") for alias in aliases
                     if "_" in alias and len(alias) >= 7):
                reason, score = "Column name contains a related field name", 75
            elif role == "date" and profile["date_ratio"] >= .9:
                reason, score = "Values resemble dates", 50
            elif role == "demand" and name in {"quantity", "qty", "units", "volume"} and profile["numeric_ratio"] >= .9:
                reason, score = "Numeric quantity; confirm whether this is demand", 55
            elif role == "product_id" and name in {"code", "id", "identifier", "reference", "material", "article"}:
                reason, score = "Identifier-like name; confirm this identifies the product", 55
            elif role == "demand" and name == "sales" and profile["numeric_ratio"] >= .9:
                reason, score = "Sales may mean units or revenue; confirm the target", 55
            else:
                continue
            candidates.append({"column": column, "score": score, "reason": reason})
        candidates.sort(key=lambda c: -c["score"])
        suggestions[role] = candidates[:3]
        matches = [c["column"] for c in candidates if c["score"] >= 90]
        mapping[role] = matches[0] if len(matches) == 1 else None
        if len(matches) > 1:
            warnings.append(f"Multiple columns match {role}; select one explicitly.")
        if spec["required"] and not mapping[role]:
            warnings.append(f"Select a column for {role}.")
    stats = [{"name": c, "missing": int(frame[c].isna().sum()),
              "examples": [str(v) for v in frame[c].dropna().head(3)]} for c in columns]
    return {"columns": columns, "rows": len(frame), "column_count": len(columns),
            "duplicates": int(frame.duplicated().sum()), "column_stats": stats,
            "mapping": mapping, "roles": ROLES, "warnings": warnings,
            "suggestions": suggestions, "source": frame.attrs.get("source", {})}

def apply_mapping(frame, mapping):
    unknown = set(mapping) - set(ROLES)
    if unknown:
        raise ValueError("Unknown roles: " + ", ".join(sorted(unknown)))
    selected = [v for v in mapping.values() if v]
    if len(selected) != len(set(selected)):
        raise ValueError("A source column can only be assigned to one role.")
    if set(selected) - set(frame.columns):
        raise ValueError("Mapped column does not exist.")
    missing = [r for r,s in ROLES.items() if s["required"] and not mapping.get(r)]
    if missing:
        raise ValueError("Select required roles: " + ", ".join(missing))
    result = frame[[v for v in mapping.values() if v]].rename(columns={v:k for k,v in mapping.items() if v})
    warnings = []
    for col in NUMERIC.intersection(result.columns):
        values = pd.to_numeric(result[col], errors="coerce")
        invalid = values.isna() | (values < 0) | (values == float("inf"))
        if col in {"lead_time_days", "ordering_cost", "holding_cost_per_unit_year"}:
            invalid |= values == 0
        if col != "demand":
            if invalid.any():
                warnings.append(f"{col}: {int(invalid.sum())} missing or invalid values are treated as unknown.")
            result[col] = values.mask(invalid)
    return result, warnings
