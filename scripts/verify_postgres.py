from pathlib import Path
import json
import os
import sys
import time

if not os.environ.get("TEST_DATABASE_URL"):
    raise SystemExit("Set TEST_DATABASE_URL to a disposable PostgreSQL database.")

os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd
from fastapi.testclient import TestClient
from backend.app.main import app

def main():
    rows = ["date,product_id,demand,inventory_on_hand"]
    rows.extend(f"{d.date()},A,{10+i%7},20" for i,d in enumerate(pd.date_range("2024-01-01", periods=70)))
    mapping = {k:k for k in ("date","product_id","demand","inventory_on_hand")}
    with TestClient(app) as client:
        upload = client.post("/api/datasets", files={"file":("fixture.csv","\n".join(rows))},
                             data={"mapping":json.dumps(mapping)})
        upload.raise_for_status()
        key = upload.json()["id"]
        response = client.post("/api/jobs", json={"dataset_id":key,"horizon":7})
        response.raise_for_status()
        job = response.json()
        for _ in range(600):
            if job["status"] in ("completed","failed"):
                break
            time.sleep(.2)
            job = client.get("/api/jobs/"+job["id"]).json()
        if job["status"] != "completed":
            raise RuntimeError("Training did not complete")
        model = job["result"]["products"]["A"]["model_id"]
        client.get("/api/models/"+model+"/forecast?horizon=7").raise_for_status()
        client.get("/api/datasets/"+key+"/results.csv").raise_for_status()
    with TestClient(app) as client:
        restored = client.get("/api/workspace")
        restored.raise_for_status()
        if restored.json()["run"] != job["result"]:
            raise RuntimeError("Workspace restoration failed")
    print("PostgreSQL upload, job, model, export and restoration verified.")

if __name__ == "__main__":
    main()
