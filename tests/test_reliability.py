import io
import json
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from backend.app.main import app
from backend.services.inventory import recommend

def upload(client, content, filename="data.csv", policy="unknown"):
    return client.post("/api/datasets", files={"file":(filename,content)},
        data={"mapping":json.dumps({"date":"date","product_id":"product_id","demand":"units_sold",
                                    "inventory_on_hand":"inventory_on_hand"}),
              "missing_inventory_policy":policy})

def test_missing_inventory_restores_after_restart():
    content=b"date,product_id,units_sold,inventory_on_hand\n2024-01-01,A,3,\n2024-01-02,A,4,0\n"
    with TestClient(app) as client:
        response=upload(client,content)
        assert response.status_code==200
        assert response.json()["overview"]["preview"][0]["inventory_on_hand"] is None
        key=response.json()["id"]
    with TestClient(app) as restarted:
        restored=restarted.get("/api/workspace")
        assert restored.status_code==200 and restored.json()["dataset"]["id"]==key

@pytest.mark.parametrize("value,expected",[("0",0),("bad",None),("-1",None),("",None)])
def test_inventory_values(value,expected):
    content=f"date,product_id,units_sold,inventory_on_hand\n2024-01-01,A,3,{value}\n".encode()
    with TestClient(app) as client:
        response=upload(client,content)
        assert response.status_code==200
        assert response.json()["overview"]["preview"][0]["inventory_on_hand"]==expected

def test_unknown_stock_is_not_zero():
    f={"average":5,"std":1,"total":35,"daily":[{"demand":5}]*7}
    assert recommend("A",f,None,7,.95,25,2)["action"]=="Insufficient information"
    assert recommend("A",f,0,7,.95,25,2)["action"]=="Reorder now"

def test_short_history_explained():
    content=b"date,product_id,units_sold,inventory_on_hand\n2024-01-01,A,3,0\n"
    with TestClient(app) as client:
        key=upload(client,content).json()["id"]
        result=client.post("/api/run",json={"dataset_id":key}).json()
        assert not result["products"] and result["skipped"][0]["observed_days"]==1

def test_empty_and_missing_ids_do_not_replace_workspace():
    with TestClient(app) as client:
        key=client.post("/api/sample").json()["id"]
        assert upload(client,b"").status_code==422
        assert upload(client,b"date,product_id,units_sold,inventory_on_hand\n2024-01-01,,3,0\n").status_code==422
        assert client.get("/api/workspace").json()["dataset"]["id"]==key

def test_excel_upload_mapping():
    buffer=io.BytesIO()
    pd.DataFrame({"date":["2024-01-01"],"product_id":["A"],"units_sold":[3],
                  "inventory_on_hand":[None]}).to_excel(buffer,index=False)
    with TestClient(app) as client:
        assert upload(client,buffer.getvalue(),"data.xlsx").status_code==200
