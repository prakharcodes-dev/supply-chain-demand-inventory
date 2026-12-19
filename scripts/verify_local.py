"""Start both services and verify the frontend proxy in one process session."""
import json
import os
import socket
import tempfile
import subprocess
import sys
import time
from datetime import date, timedelta
from pathlib import Path
from urllib.request import Request, urlopen

root = Path(__file__).resolve().parents[1]
def available_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]

api_port, web_port = available_port(), available_port()
while web_port == api_port:
    web_port = available_port()
def request(path, body=None):
    data = None if body is None else json.dumps(body).encode()
    req = Request(f"http://127.0.0.1:{web_port}" + path, data=data,
                  headers={"Content-Type": "application/json", "Accept": "text/html" if path == "/" else "application/json"},
                  method="POST" if body is not None else "GET")
    with urlopen(req, timeout=60) as response:
        return response.read()

def upload(path, csv_bytes, mapping=None):
    boundary = "SupplyPlanningTestBoundary"
    parts = [f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"fixture.csv\"\r\nContent-Type: text/csv\r\n\r\n".encode(), csv_bytes, b"\r\n"]
    if mapping is not None:
        parts += [f"--{boundary}\r\nContent-Disposition: form-data; name=\"mapping\"\r\n\r\n".encode(),
                  json.dumps(mapping).encode(), b"\r\n"]
    parts.append(f"--{boundary}--\r\n".encode())
    req = Request(f"http://127.0.0.1:{web_port}" + path, data=b"".join(parts), method="POST",
                  headers={"Content-Type":f"multipart/form-data; boundary={boundary}"})
    with urlopen(req, timeout=60) as response:
        return json.load(response)

processes = []
temporary_db = tempfile.TemporaryDirectory()
try:
    processes.append(subprocess.Popen([sys.executable, "-m", "uvicorn", "backend.app.main:app",
                                      "--host", "127.0.0.1", "--port", str(api_port)], cwd=root,
                                      env={**os.environ, "SUPPLY_DB":str(Path(temporary_db.name)/"test.db")}))
    processes.append(subprocess.Popen(["node", "node_modules/vite/bin/vite.js", "--host",
                                      "127.0.0.1", "--port", str(web_port), "--strictPort"], cwd=root/"frontend",
                                      env={**os.environ, "API_TARGET":f"http://127.0.0.1:{api_port}"}))
    for attempt in range(60):
        if any(p.poll() is not None for p in processes):
            raise RuntimeError("A service exited during startup")
        try:
            request("/api/health")
            break
        except OSError:
            if any(p.poll() is not None for p in processes):
                raise RuntimeError("A service exited during startup")
            time.sleep(1)
    else:
        raise RuntimeError("Services did not start")
    assert b"root" in request("/")
    sample = json.loads(request("/api/sample", {}))
    run = json.loads(request("/api/run", {"dataset_id":sample["id"], "product_limit":2, "horizon":7}))
    assert len(run["recommendations"]) == 2
    print("Frontend proxy verified", sample["overview"]["stats"], "recommendations", len(run["recommendations"]))
    # Synthetic fixture for mapping verification, separate from the UCI sample.
    rows = ["date,product_id,units_sold,inventory_on_hand,lead_time_days,ordering_cost,holding_cost_per_unit_year"]
    for i in range(100):
        rows.append(f"{date(2024,1,1)+timedelta(days=i)},A,{10+i%7},4,3,20,2")
    content = "\n".join(rows).encode()
    inspected = upload("/api/datasets/inspect", content)
    assert inspected["mapping"]["demand"] == "units_sold"
    mapped = upload("/api/datasets", content, inspected["mapping"])
    result = json.loads(request("/api/run", {"dataset_id":mapped["id"], "horizon":7}))
    assert result["recommendations"][0]["stock"] == 4
    assert result["recommendations"][0]["input_sources"]["ordering_cost"].startswith("Dataset")
    print("Synthetic mapping and inventory workflow verified")
    job = json.loads(request("/api/jobs", {"dataset_id":mapped["id"], "horizon":14}))
    for _ in range(300):
        job = json.loads(request("/api/jobs/"+job["id"]))
        if job["status"] in ("completed","failed"):
            break
        time.sleep(.2)
    assert job["status"] == "completed", job
    model = job["result"]["products"]["A"]["model_id"]
    assert len(json.loads(request("/api/models/"+model+"/forecast?horizon=7"))["daily"]) == 7
    assert b"product_id" in request("/api/datasets/"+mapped["id"]+"/results.csv")
    processes[0].terminate()
    processes[0].wait(timeout=15)
    processes.append(subprocess.Popen([sys.executable, "-m", "uvicorn", "backend.app.main:app",
        "--host", "127.0.0.1", "--port", str(api_port)], cwd=root,
        env={**os.environ, "SUPPLY_DB":str(Path(temporary_db.name)/"test.db")}))
    for _ in range(60):
        try:
            restored = json.loads(request("/api/workspace"))
            break
        except OSError:
            time.sleep(1)
    else:
        raise RuntimeError("Backend failed to restart")
    assert restored["run"] == job["result"]
    print("Background job, model reload, export and backend restart verified")
finally:
    for process in processes:
        if process.poll() is None:
            process.terminate()
    for process in processes:
        process.wait(timeout=15)
    temporary_db.cleanup()
