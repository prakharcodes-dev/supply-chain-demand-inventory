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
    return re.sub(r"[\s-]+", "_", str(name).strip().lower())

def inspect(frame):
    columns = list(frame.columns)
    mapping = {}
    warnings = []
    for role, spec in ROLES.items():
        matches = [c for c in columns if normalize(c) in spec["aliases"]]
        mapping[role] = matches[0] if len(matches) == 1 else None
        if len(matches) > 1:
            warnings.append(f"Multiple columns match {role}; select one explicitly.")
        if spec["required"] and not mapping[role]:
            warnings.append(f"Select a column for {role}.")
    stats = [{"name": c, "missing": int(frame[c].isna().sum()),
              "examples": [str(v) for v in frame[c].dropna().head(3)]} for c in columns]
    return {"columns": columns, "rows": len(frame), "column_count": len(columns),
            "duplicates": int(frame.duplicated().sum()), "column_stats": stats,
            "mapping": mapping, "roles": ROLES, "warnings": warnings}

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
