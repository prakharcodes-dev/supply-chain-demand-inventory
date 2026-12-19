"""Production entry point for a same-origin frontend and API."""
from fastapi.staticfiles import StaticFiles
from backend.app.main import app
from backend.services.data import ROOT

app.mount("/", StaticFiles(directory=ROOT / "frontend/dist", html=True), name="frontend")
