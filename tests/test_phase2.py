import json
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import pandas as pd
import pytest
from backend.services import data
from backend.services.forecast import metrics, run_product, infer, summarize, dump_model, load_model
from backend.services.models import CrostonSBA, RidgeRegression
from backend.services.inventory import recommend
from backend.database import store
from fastapi.testclient import TestClient
from backend.app.main import app

def test_quality_preserves_zero_and_large_sales_and_separates_adjustments():
    content = b"date,product_id,demand,transaction_status\n2024-01-01,A,0,sale\n2024-01-02,A,10000,sale\n2024-01-02,A,10000,sale\n2024-01-03,A,-5,return\n2024-01-04,A,4,cancelled\n2024-01-05,A,3,sale\n"
    frame, report = data.parse(content, "test.csv")
    q = report["quality"]
    assert len(frame) == 3 and frame.demand.sum() == 10003
    assert q["source_duplicates"] == 1 and q["cancelled_or_return_rows"] == 2
    assert q["products"][0]["zero_days"] == 1 and q["products"][0]["missing_days"] > 0
    assert len(q["adjustments"]) == 2

def test_zero_metrics_and_croston():
    assert metrics([0,0],[1,2])["wape"] is None
    model = CrostonSBA().fit(pd.Series([0., 3., 0., 0., 6., 0.]))
    assert model.level > 0
    restored = load_model("croston_sba", dump_model(model))
    assert restored.level == model.level
    assert CrostonSBA().fit(pd.Series([0.,0.,0.])).level == 0

def test_distinct_source_lines_survive_daily_aggregation():
    content = b"date,product_id,demand,reference\n2024-01-01,A,5,one\n2024-01-01,A,5,two\n2024-01-01,A,5,two\n"
    frame, report = data.parse(content,"test.csv")
    assert frame.demand.sum() == 10
    assert report["duplicates_removed"] == 1

def test_ridge_roundtrip_and_holdout_isolation():
    model = RidgeRegression().fit(np.array([[1.,2.],[2.,4.],[3.,5.]]), np.array([2.,4.,6.]))
    restored = load_model("ridge", dump_model(model))
    assert restored.predict([[4.,6.]]) == pytest.approx(model.predict([[4.,6.]]))
    frame = pd.DataFrame({"date":pd.date_range("2023-01-01",periods=90),
                          "demand":[0 if i%4==0 else 8+i%7 for i in range(90)]})
    first = run_product(frame, 7)
    frame.loc[72:,"demand"] = 9999
    second = run_product(frame, 7)
    assert first["validation_metrics"] == second["validation_metrics"]
    assert first["best"] == second["best"]
    assert first["backtest_folds"] >= 2
    assert "croston_sba" in first["metrics"]
    assert infer(first["_artifact"],7) == first["daily"]
    assert summarize({"A":first})["selected"]["observations"] > 0

@pytest.mark.parametrize("stock,risk", [(None,"Unknown"),(0,"Critical"),(5,"High"),(70,"Medium"),(100,"Low"),(1000000,"Low")])
def test_inventory_risk_and_extremes(stock,risk):
    f={"average":10,"std":2,"total":70,"daily":[{"demand":10}]*7,"observed_days":60,"calendar_days":70}
    result=recommend("A",f,stock,7,.95,25,2)
    assert result["risk"]==risk
    if stock==1000000:
        assert result["inventory_warning"]

def test_negative_and_sparse_inventory():
    f={"average":10,"std":2,"total":70,"daily":[{"demand":10}]*7,"observed_days":10,"calendar_days":70}
    with pytest.raises(ValueError):
        recommend("A",f,-1,7,.95,25,2)
    result=recommend("A",f,10,7,.95,25,2)
    assert result["safety_stock"] is None and result["risk"]=="Unknown"

def test_sqlite_concurrent_revision_and_legacy_read():
    store.init()
    def save(i):
        return store.save_model(str(i),"dataset","A",{"revision":2},{"level":1})
    with ThreadPoolExecutor(max_workers=4) as pool:
        ids=list(pool.map(save,range(8)))
    assert len(set(ids))==1
    assert store.get_model(ids[0])==({"revision":2},{"level":1})

def test_postgres_sql_translation_without_server():
    class Recorder:
        def execute(self, sql, args):
            return sql,args
    adapter=store.PostgresConnection(Recorder())
    sql,args=adapter.execute("INSERT OR IGNORE INTO model_revisions VALUES (?, ?, ?, 2, ?, ?)",("id",))
    assert "ON CONFLICT DO NOTHING" in sql and "%s" in sql and "?" not in sql
    sql,_=adapter.execute("INSERT OR REPLACE INTO workspace VALUES (1, ?, NULL)",("id",))
    assert "ON CONFLICT (id) DO UPDATE" in sql
    sql,_=adapter.execute("SELECT d.id FROM datasets d ORDER BY d.rowid DESC")
    assert "d.rowid" not in sql

def test_adjustments_export_and_interrupted_job_recovery():
    with TestClient(app) as client:
        mapping={"date":"date","product_id":"product_id","demand":"demand","transaction_status":"transaction_status"}
        content=b"date,product_id,demand,transaction_status\n2024-01-01,A,5,sale\n2024-01-02,A,-2,return\n"
        response=client.post("/api/datasets",files={"file":("x.csv",content)},
                             data={"mapping":json.dumps(mapping)})
        key=response.json()["id"]
        exported=client.get("/api/datasets/"+key+"/adjustments.csv")
        assert exported.status_code==200 and "-2" in exported.text
        job,_=store.create_job("interrupted","fingerprint",{})
        store.update_job(job,"running")
    with TestClient(app) as restarted:
        assert restarted.get("/api/jobs/"+job).json()["status"]=="failed"
