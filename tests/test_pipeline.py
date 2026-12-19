import json
import time
import pytest
import pandas as pd
from fastapi.testclient import TestClient
from backend.app.main import app
from backend.services.forecast import run_product, infer
from backend.services.inventory import recommend

def test_expanding_backtest_and_artifact_roundtrip():
    frame=pd.DataFrame({"date":pd.date_range("2023-01-01",periods=100),
                        "demand":[8+i%7 for i in range(100)]})
    result=run_product(frame,7)
    assert 1 <= result["backtest_folds"] <= 3
    assert result["metrics"][result["best"]]["observations"] > 0
    assert "bias" in result["validation_metrics"][result["best"]]
    artifact=json.loads(json.dumps(result["_artifact"]))
    assert [r["demand"] for r in infer(artifact,7)] == pytest.approx([r["demand"] for r in result["daily"]])
    assert len(result["actual_vs_predicted"]) == result["split"]["test_days"]

def test_inventory_position_and_unknown():
    f={"average":10,"std":2,"total":70,"daily":[{"demand":10}]*7}
    r=recommend("A",f,10,5,.95,25,2,incoming=40,backorders=3,lead_std=1,unit_cost=4)
    assert r["inventory_position"]==47
    assert r["lead_demand"]==50
    assert r["risk"]=="High"
    assert r["inventory_value"]==40
    assert r["safety_stock"]>0
    assert recommend("A",f,None,5,.95,25,2)["quantity"] is None
    with pytest.raises(ValueError):
        recommend("A",f,1,0,.95,25,2)

def test_jobs_models_workspace_and_export():
    rows=["date,product_id,units_sold,inventory_on_hand"]
    for i,day in enumerate(pd.date_range("2024-01-01",periods=70)):
        rows.append(f"{day.date()},A,{10+i%7},20")
    with TestClient(app) as c:
        mapping={"date":"date","product_id":"product_id","demand":"units_sold","inventory_on_hand":"inventory_on_hand"}
        upload=c.post("/api/datasets",files={"file":("test.csv","\n".join(rows))},
                      data={"mapping":json.dumps(mapping)})
        assert upload.status_code==200
        request={"dataset_id":upload.json()["id"],"horizon":7}
        job=c.post("/api/jobs",json=request)
        assert job.status_code==202
        job=job.json()
        duplicate=c.post("/api/jobs",json=request).json()
        assert job["id"]==duplicate["id"]
        for _ in range(300):
            job=c.get("/api/jobs/"+job["id"]).json()
            if job["status"] in ("completed","failed"): break
            time.sleep(.1)
        assert job["status"]=="completed",job
        result=job["result"]
        model=result["products"]["A"]["model_id"]
        assert c.get("/api/models/"+model).json()["product_id"]=="A"
        prediction=c.get("/api/models/"+model+"/forecast?horizon=7")
        assert prediction.status_code==200
        assert prediction.json()["daily"]==result["products"]["A"]["daily"]
        assert c.get("/api/workspace").json()["run"]==result
        assert c.get("/api/datasets/"+request["dataset_id"]+"/results.csv").status_code==200
        second=c.post("/api/run",json={**request,"horizon":14}).json()
        assert second["products"]["A"]["model_id"]==model
        assert len(second["products"]["A"]["daily"])==14
    with TestClient(app) as restarted:
        assert restarted.get("/api/models/"+model+"/forecast").status_code==200
        assert restarted.get("/api/workspace").json()["run"] is not None
