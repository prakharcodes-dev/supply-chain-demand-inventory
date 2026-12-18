"""Synthetic fixtures exercise mapping and time-series behavior."""
import json
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from backend.app.main import app
from backend.services import schema, data
from backend.services.forecast import daily_series, run_product

def fixture_csv():
    rows = []
    for i, date in enumerate(pd.date_range("2024-01-01", periods=100)):
        for product in ["A", "B"]:
            if i == 22:
                continue
            rows.append({"date": str(date.date()), "product_id": product, "category": "Home",
                         "units_sold": 10+i%7, "unit_price": 5, "inventory_on_hand": 4,
                         "lead_time_days": 3, "supplier_id": "S1", "ordering_cost": 20,
                         "holding_cost_per_unit_year": 2})
    return pd.DataFrame(rows).to_csv(index=False).encode()

def test_mapping_and_inventory_workflow():
    content = fixture_csv()
    raw = data.read_table(content, "fixture.csv")
    info = schema.inspect(raw)
    assert info["mapping"]["demand"] == "units_sold"
    assert info["mapping"]["inventory_on_hand"] == "inventory_on_hand"
    with TestClient(app) as client:
        inspected = client.post("/api/datasets/inspect", files={"file":("fixture.csv", content)})
        assert inspected.status_code == 200
        uploaded = client.post("/api/datasets", files={"file":("fixture.csv", content)},
                               data={"mapping":json.dumps(info["mapping"])})
        assert uploaded.status_code == 200, uploaded.text
        body = uploaded.json()
        assert body["validation"]["missing_product_days"] == 2
        response = client.post("/api/run", json={"dataset_id":body["id"], "product_limit":2, "horizon":7})
        assert response.status_code == 200, response.text
        result = response.json()
        assert len(result["recommendations"]) == 2
        assert result["recommendations"][0]["stock"] == 4
        assert result["recommendations"][0]["input_sources"]["ordering_cost"].startswith("Dataset")
        assert result["products"]["A"]["missing_days"] == 1

def test_ambiguous_and_manual_mapping():
    frame = pd.DataFrame({"date":["2024-01-01"], "product_id":["A"], "units_sold":[3], "demand":[4]})
    info = schema.inspect(frame)
    assert info["mapping"]["demand"] is None
    with pytest.raises(ValueError):
        schema.apply_mapping(frame, info["mapping"])
    mapping = {**info["mapping"], "demand":"units_sold"}
    mapped, _ = schema.apply_mapping(frame, mapping)
    assert mapped.demand.iloc[0] == 3

def test_missing_days_and_future_do_not_change_validation():
    frame, _ = data.parse(fixture_csv(), "fixture.csv")
    a = frame[frame.product_id == "A"].copy()
    series = daily_series(a)
    assert pd.isna(series.iloc[22])
    first = run_product(a, 5)
    a.loc[a.date >= series.index[80], "demand"] = 10000
    second = run_product(a, 5)
    assert first["validation_metrics"] == second["validation_metrics"]
    assert first["best"] == second["best"]
