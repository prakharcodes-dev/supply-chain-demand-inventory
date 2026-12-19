from contextlib import asynccontextmanager
from uuid import uuid4
from io import StringIO
import csv
import json
import logging
from datetime import datetime, timezone
from zipfile import BadZipFile
from openpyxl.utils.exceptions import InvalidFileException
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, JSONResponse
from pydantic import BaseModel, Field
from typing import Literal
from backend.services import data, schema, quality
from backend.services.forecast import forecast, infer, for_horizon, summarize
from backend.services.inventory import recommend
from backend.database import store
from backend.services import jobs

@asynccontextmanager
async def lifespan(app):
    store.init()
    yield

app = FastAPI(title="Supply Planning API", lifespan=lifespan)
log = logging.getLogger("uvicorn.error")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["GET","POST"], allow_headers=["*"])

@app.exception_handler(Exception)
async def unexpected_error(request: Request, exc: Exception):
    log.exception(json.dumps({"event":"request_failed", "path":request.url.path}), exc_info=exc)
    return JSONResponse(status_code=500, content={"detail":"The request could not be completed. Check server logs."})

def get_dataset(key):
    try:
        frame, report = store.load(key)
        if "quality" not in report:
            report["quality"] = {"date_start":str(frame.date.min().date()),
                                 "date_end":str(frame.date.max().date()),
                                 "products":quality.product_quality(frame),
                                 "source_unavailable":True}
        return frame, report
    except KeyError:
        raise HTTPException(404, "Dataset not found")

def register(frame, report, name):
    key = str(uuid4())
    overview = data.overview(frame)
    store.save_active(key, name, frame, report)
    log.info(json.dumps({"event":"dataset_activated", "dataset_id":key, "rows":len(frame)}))
    return {"id": key, "name": name, "validation": report, "overview": overview}

@app.get("/api/health")
def health():
    return {"status": "ok"}

@app.get("/api/workspace")
def restore_workspace():
    current = store.workspace()
    if current is None:
        return {"dataset": None, "run": None}
    key, name, result = current
    frame, report = get_dataset(key)
    return {"dataset": {"id": key, "name": name, "validation": report, "overview": data.overview(frame)},
            "run": result}

@app.post("/api/sample")
def load_sample():
    frame, report = data.sample()
    return register(frame, report, "UCI Online Retail sample")

async def read_upload(file):
    content = await file.read(20_000_001)
    if len(content) > 20_000_000:
        raise HTTPException(413, "File exceeds 20 MB")
    return content

@app.post("/api/datasets/inspect")
async def inspect_upload(file: UploadFile = File(...)):
    content = await read_upload(file)
    try:
        return {**schema.inspect(data.read_table(content, file.filename or "")), "name": file.filename}
    except (ValueError, TypeError, OSError, UnicodeError, BadZipFile, EOFError, InvalidFileException) as exc:
        raise HTTPException(422, str(exc))

@app.post("/api/datasets")
async def upload(file: UploadFile = File(...), mapping: str = Form(...),
                 missing_inventory_policy: Literal["unknown", "assume"] = Form("unknown")):
    content = await read_upload(file)
    try:
        selected = json.loads(mapping)
        if not isinstance(selected, dict):
            raise ValueError("Mapping must be an object.")
        frame, report = data.parse(content, file.filename or "", selected)
        report["missing_inventory_policy"] = missing_inventory_policy
        return register(frame, report, file.filename)
    except (ValueError, TypeError, OSError, UnicodeError, BadZipFile, EOFError, InvalidFileException) as exc:
        raise HTTPException(422, str(exc))

@app.get("/api/datasets/{key}")
def overview(key: str):
    frame, report = get_dataset(key)
    return {"id": key, "validation": report, "overview": data.overview(frame)}

@app.get("/api/datasets")
def datasets():
    return store.list_datasets()

@app.post("/api/datasets/{key}/activate")
def activate_dataset(key: str):
    get_dataset(key)
    store.activate(key)
    return restore_workspace()

@app.get("/api/datasets/{key}/results.csv")
def export_results(key: str):
    result = store.get_result(key)
    if result is None:
        raise HTTPException(404, "No saved results for this dataset")
    stream = StringIO()
    fields = ["product_id","stock","incoming_orders","backorders","inventory_position","planning_basis",
              "forecast","lead_demand","safety_stock","reorder_point","eoq","quantity","risk","action","reason"]
    writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(result["recommendations"])
    return Response(stream.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="inventory-results.csv"'})

@app.get("/api/datasets/{key}/forecasts.csv")
def export_forecasts(key: str):
    result = store.get_result(key)
    if result is None:
        raise HTTPException(404, "No saved results for this dataset")
    stream = StringIO()
    writer = csv.writer(stream)
    writer.writerow(["product_id","date","forecast","model"])
    for product, forecast_result in result["products"].items():
        for day in forecast_result["daily"]:
            writer.writerow([product,day["date"],day["demand"],forecast_result["best"]])
    return Response(stream.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="demand-forecasts.csv"'})

@app.get("/api/datasets/{key}/download")
def download(key: str):
    frame, _ = get_dataset(key)
    return Response(frame.to_csv(index=False), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="processed.csv"'})

@app.get("/api/datasets/{key}/adjustments.csv")
def export_adjustments(key: str):
    _, report = get_dataset(key)
    if report["quality"].get("source_unavailable"):
        raise HTTPException(404, "Original source diagnostics are unavailable")
    stream = StringIO()
    writer = csv.DictWriter(stream, fieldnames=["date","product_id","transaction_id","status","type","quantity","reason"])
    writer.writeheader()
    writer.writerows(report["quality"].get("adjustments", []))
    return Response(stream.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="adjustments.csv"'})

class RunRequest(BaseModel):
    dataset_id: str
    horizon: int = Field(default=14, ge=1, le=90)
    product_limit: int = Field(default=10, ge=1, le=50)
    lead_days: int = Field(default=7, ge=1, le=365)
    service: float = Field(default=.95, gt=.5, lt=1)
    ordering_cost: float = Field(default=25, gt=0)
    holding_cost: float = Field(default=2, gt=0)
    stock: dict[str, float] = Field(default_factory=dict)
    default_stock: float = Field(default=100, ge=0)

@app.post("/api/jobs", status_code=202)
def start_job(req: RunRequest):
    get_dataset(req.dataset_id)
    if any(v < 0 for v in req.stock.values()):
        raise HTTPException(422, "Stock cannot be negative")
    job = jobs.submit(req.model_dump(), lambda: run(req))
    if job["status"] == "completed":
        store.save_result(req.dataset_id, job["result"])
    return job

@app.get("/api/jobs/{job_id}")
def job_status(job_id: str):
    try:
        return store.get_job(job_id)
    except KeyError:
        raise HTTPException(404, "Job not found")

@app.post("/api/run")
def run(req: RunRequest):
    if any(v < 0 for v in req.stock.values()):
        raise HTTPException(422, "Stock cannot be negative")
    frame, report = get_dataset(req.dataset_id)
    first = frame.groupby("product_id").date.min()
    eligible = first[(frame.date.max() - first).dt.days >= 27].index
    top = frame[frame.product_id.isin(eligible)].groupby("product_id").demand.sum().nlargest(req.product_limit).index
    cached_models = {p: store.model_for(req.dataset_id, p) for p in top}
    untrained = [p for p in top if not cached_models[p] or "evaluation" not in cached_models[p][1]]
    result = forecast(frame[frame.product_id.isin(untrained)], req.horizon, frame.date.max())
    for product, cached in cached_models.items():
        if product in untrained:
            continue
        model_id, metadata, artifact = cached
        f = dict(metadata["evaluation"])
        f = for_horizon(f, req.horizon)
        f["trained_at"] = metadata["trained_at"]
        f["daily"] = infer(artifact, req.horizon)
        f["total"] = sum(d["demand"] for d in f["daily"])
        f["generated_at"] = datetime.now(timezone.utc).isoformat()
        result["products"][product] = f
    for product, f in result["products"].items():
        artifact = f.pop("_artifact", None)
        cached = store.model_for(req.dataset_id, product)
        if cached and "evaluation" in cached[1]:
            model_id = cached[0]
        else:
            model_id = str(uuid4())
            metadata = {"model_id": model_id, "dataset_id": req.dataset_id, "product_id": product,
                        "algorithm": f["best"], "training_start": f["training_start"],
                        "training_end": f["training_end"], "trained_at": f["generated_at"],
                        "parameters": ({"trees":40,"max_depth":7,"seed":42} if f["best"]=="random_forest"
                            else {"alpha":artifact["state"]["alpha"]} if f["best"]=="exponential_smoothing"
                            else {"alpha":10} if f["best"]=="ridge"
                            else {"alpha":.1} if f["best"]=="croston_sba" else {}),
                        "validation_metrics": f["validation_metrics"], "test_metrics": f["metrics"],
                        "format_version": 2, "location": "database:model_revisions",
                        "evaluation": dict(f)}
            model_id = store.save_model(model_id, req.dataset_id, product, metadata, artifact)
            f["trained_at"] = metadata["trained_at"]
        f["model_id"] = model_id
    for product in first.index.difference(eligible)[:req.product_limit]:
        rows = frame[frame.product_id == product]
        result["skipped"].append({"product_id": product, "reason": "At least 28 calendar days are required.",
            "start": str(rows.date.min().date()), "end": str(rows.date.max().date()),
            "observed_days": int(rows.date.nunique())})
    recommendations = []
    for product, f in result["products"].items():
        rows = frame[frame.product_id == product]
        sources = {}
        def latest(column, fallback):
            if column in rows:
                if column in {"inventory_on_hand", "incoming_orders", "backorders", "available_inventory"}:
                    snapshot = rows.loc[rows.date == rows.date.max(), column]
                    values = snapshot.dropna().unique()
                    if len(values) == 1 and snapshot.notna().all() and values[0] >= 0:
                        sources[column] = f"Dataset, {rows.date.max().date()}"
                        return float(values[0])
                    sources[column] = "Unknown or conflicting latest snapshot"
                    return fallback
                available = rows.loc[rows[column].notna() & (rows[column] > 0)]
                if column in {"inventory_on_hand", "incoming_orders", "backorders", "available_inventory", "unit_cost"}:
                    available = rows.loc[rows[column].notna() & (rows[column] >= 0)]
                if not available.empty:
                    day = available.date.max()
                    values = available.loc[available.date == day, column].unique()
                    if len(values) == 1:
                        sources[column] = f"Dataset, {day.date()}"
                        return float(values[0])
            sources[column] = "Configured assumption"
            return fallback
        stock = latest("inventory_on_hand", req.default_stock if report.get("missing_inventory_policy") == "assume" else None)
        if stock is None:
            sources["inventory_on_hand"] = "Unknown"
        if product in req.stock:
            stock = req.stock[product]
            sources["inventory_on_hand"] = "User override"
        lead = latest("lead_time_days", req.lead_days)
        ordering = latest("ordering_cost", req.ordering_cost)
        holding = latest("holding_cost_per_unit_year", req.holding_cost)
        incoming = latest("incoming_orders", None)
        backorders = latest("backorders", None)
        available = latest("available_inventory", None)
        unit_cost = latest("unit_cost", None)
        lead_std = 0.
        if "lead_time_days" in rows:
            history = [s.dropna().unique() for _,s in rows.groupby("date").lead_time_days]
            values = [v[0] for v in history if len(v)==1 and v[0]>0]
            if len(values)>=3:
                lead_std = float(__import__("numpy").std(values, ddof=1))
        recommendations.append({**recommend(product, f, stock, lead, req.service, ordering, holding,
                                incoming, backorders, available, lead_std, unit_cost),
                                "input_sources": sources})
    output = {**result, "evaluation_summary":summarize(result["products"]), "recommendations": recommendations,
              "assumptions": req.model_dump(), "selected_products": len(top)}
    store.save_result(req.dataset_id, output)
    return output

@app.get("/api/models/{model_id}")
def model_metadata(model_id: str):
    try:
        return store.get_model(model_id)[0]
    except KeyError:
        raise HTTPException(404, "Model not found")

@app.get("/api/models/{model_id}/forecast")
def model_forecast(model_id: str, horizon: int = 14):
    if not 1 <= horizon <= 90:
        raise HTTPException(422, "Horizon must be between 1 and 90 days")
    try:
        metadata, artifact = store.get_model(model_id)
    except KeyError:
        raise HTTPException(404, "Model not found")
    return {"metadata": metadata, "daily": infer(artifact, horizon)}

