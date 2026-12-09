import os

# Tests run on an in-memory-style SQLite file; must be set before the app is imported.
os.environ["DATABASE_URL"] = "sqlite:///./test_voxflow.db"
os.environ["CORS_ORIGINS"] = "http://localhost:5173"

import pytest
from fastapi.testclient import TestClient

from app.database import Base, engine
from app.main import app


@pytest.fixture(autouse=True)
def _db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield


@pytest.fixture
def client():
    return TestClient(app)
