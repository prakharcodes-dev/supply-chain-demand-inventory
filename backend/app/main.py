from contextlib import asynccontextmanager
from uuid import uuid4
from io import StringIO
import json
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel, Field
from backend.services import data, schema
from backend.services.forecast import forecast
from backend.services.inventory import recommend
from backend.database import store

@asynccontextmanager
async def lifespan(app):
    store.init()
    yield

app = FastAPI(title="Supply Planning API", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["GET","POST"], allow_headers=["*"])

def get_dataset(key):
    try:
        return store.load(key)
    except KeyError:
        raise HTTPException(404, "Dataset not found")

def register(frame, report, name):
    key = str(uuid4())
    store.save(key, name, frame, report)
    store.activate(key)
    return {"id": key, "name": name, "validation": report, "overview": data.overview(frame)}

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
    except (ValueError, TypeError, OSError, UnicodeError) as exc:
        raise HTTPException(422, str(exc))

@app.post("/api/datasets")
async def upload(file: UploadFile = File(...), mapping: str = Form(...)):
    content = await read_upload(file)
    try:
        selected = json.loads(mapping)
        if not isinstance(selected, dict):
            raise ValueError("Mapping must be an object.")
        frame, report = data.parse(content, file.filename or "", selected)
        return register(frame, report, file.filename)
    except (ValueError, TypeError, OSError, UnicodeError) as exc:
        raise HTTPException(422, str(exc))

@app.get("/api/datasets/{key}")
def overview(key: str):
    frame, report = get_dataset(key)
    return {"id": key, "validation": report, "overview": data.overview(frame)}

@app.get("/api/datasets/{key}/download")
def download(key: str):
    frame, _ = get_dataset(key)
    return Response(frame.to_csv(index=False), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="processed.csv"'})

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

@app.post("/api/run")
def run(req: RunRequest):
    if any(v < 0 for v in req.stock.values()):
        raise HTTPException(422, "Stock cannot be negative")
    frame, _ = get_dataset(req.dataset_id)
    first = frame.groupby("product_id").date.min()
    eligible = first[(frame.date.max() - first).dt.days >= 27].index
    top = frame[frame.product_id.isin(eligible)].groupby("product_id").demand.sum().nlargest(req.product_limit).index
    result = forecast(frame[frame.product_id.isin(top)], req.horizon, frame.date.max())
    recommendations = []
    for product, f in result["products"].items():
        rows = frame[frame.product_id == product]
        sources = {}
        def latest(column, fallback):
            if column in rows:
                available = rows.loc[rows[column].notna() & (rows[column] > 0)]
                if column == "inventory_on_hand":
                    available = rows.loc[rows[column].notna() & (rows[column] >= 0)]
                if not available.empty:
                    day = available.date.max()
                    values = available.loc[available.date == day, column].unique()
                    if len(values) == 1:
                        sources[column] = f"Dataset, {day.date()}"
                        return float(values[0])
            sources[column] = "Configured assumption"
            return fallback
        stock = latest("inventory_on_hand", req.default_stock)
        if product in req.stock:
            stock = req.stock[product]
            sources["inventory_on_hand"] = "User override"
        lead = latest("lead_time_days", req.lead_days)
        ordering = latest("ordering_cost", req.ordering_cost)
        holding = latest("holding_cost_per_unit_year", req.holding_cost)
        recommendations.append({**recommend(product, f, stock, lead, req.service, ordering, holding),
                                "input_sources": sources})
    output = {**result, "recommendations": recommendations,
              "assumptions": req.model_dump(), "selected_products": len(top)}
    store.save_result(req.dataset_id, output)
    return output

