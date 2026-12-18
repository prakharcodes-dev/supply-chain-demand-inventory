import sqlite3
import pytest
from backend.database import store

@pytest.fixture(autouse=True)
def isolated_workspace(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "connect", lambda: sqlite3.connect(tmp_path / "test.db"))
