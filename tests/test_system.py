import io
import pytest
import pandas as pd
from fastapi.testclient import TestClient
from backend.services.data import parse, clean, overview, sample
from backend.services.features import supervised
from backend.services.forecast import metrics, run_product
from backend.services.inventory import recommend
from backend.app.main import app

def test_clean_and_overview():
    frame, report = parse(b"date,product_id,demand\n2020-01-01,A,3\n2020-01-01,A,3\nbad,B,-1\n", "x.csv")
    assert len(frame) == 1
    assert report["duplicates_removed"] == 1
    assert overview(frame)["stats"]["demand"] == 3
    with pytest.raises(ValueError):
        clean(pd.DataFrame({"a":[1]}))

def test_features_forecast_metrics():
    dates = pd.date_range("2020-01-01", periods=80)
    frame = pd.DataFrame({"date": dates, "demand": [5+i%7 for i in range(80)]})
    series = frame.set_index("date").demand
    x,y = supervised(series)
    assert x.shape == (66,6)
    result = run_product(frame, 5)
    assert len(result["daily"]) == 5
    assert set(result["metrics"]) == {"naive","seasonal_naive","moving_average","exponential_smoothing","linear","random_forest","ridge"}
    assert metrics([0,0],[1,0])["mape"] is None
    assert metrics([0,0],[1,0])["wape"] is None

def test_inventory():
    f = {"average": 10., "std": 2., "total": 140., "daily":[{"demand":10.}]*14}
    r = recommend("A", f, 5, 7, .95, 25, 2)
    assert r["reorder_point"] > 70
    assert r["action"] == "Reorder now" and r["risk"] == "High"
    assert r["quantity"] > 0

def test_api_workflow():
    with TestClient(app) as client:
        assert client.get("/api/health").status_code == 200
        response = client.post("/api/datasets", files={"file":("bad.csv",b"a,b\n1,2")})
        assert response.status_code == 422
        sample_data = client.post("/api/sample")
        assert sample_data.status_code == 200
        key = sample_data.json()["id"]
        assert client.get(f"/api/datasets/{key}/download").status_code == 200
        result = client.post("/api/run",json={"dataset_id":key,"product_limit":1,"horizon":7})
        assert result.status_code == 200, result.text
        assert len(result.json()["recommendations"]) == 1

def test_excel_upload():
    buffer = io.BytesIO()
    pd.DataFrame({"date":["2020-01-01"],"product_id":["A"],"demand":[2]}).to_excel(buffer,index=False)
    frame, _ = parse(buffer.getvalue(), "data.xlsx")
    assert frame.demand.iloc[0] == 2

