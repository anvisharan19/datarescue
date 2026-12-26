import os

import pytest


@pytest.fixture(scope="session")
def api():
    if "datarescue_test" not in os.environ.get("DATABASE_URL", ""):
        pytest.skip("needs the test database: docker compose run --rm --build tests")
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as client:
        yield client


@pytest.fixture
def conn(api):
    from app.db import connect

    with connect(autocommit=True) as c:
        c.execute("TRUNCATE imports CASCADE")
        yield c
