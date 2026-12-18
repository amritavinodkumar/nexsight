"""Test configuration: an isolated PostgreSQL database seeded with the deterministic demo institution.

Set NEXSIGHT_TEST_DATABASE_URL to override (default: the local `nexsight_test` database)."""
import os

os.environ["NEXSIGHT_DATABASE_URL"] = os.environ.get(
    "NEXSIGHT_TEST_DATABASE_URL", "postgresql+psycopg://nexsight:nexsight@localhost:5432/nexsight_test")
os.environ.setdefault("NEXSIGHT_ENV", "test")
os.environ["NEXSIGHT_TASK_BACKEND"] = "inline"
os.environ["NEXSIGHT_DEMO_MODE"] = "true"
os.environ["NEXSIGHT_LLM_PROVIDER"] = "local"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.core.db import Base, SessionLocal, engine, init_db  # noqa: E402
from app.core import models as m  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def seeded():
    Base.metadata.drop_all(engine)
    init_db()
    from app.seed.demo import seed_demo
    with SessionLocal() as db:
        stats = seed_demo(db)
        db.commit()
    return stats


@pytest.fixture()
def db():
    with SessionLocal() as s:
        yield s


@pytest.fixture(scope="session")
def app():
    from app.main import app as fastapi_app
    return fastapi_app


PERSONAS = {
    "principal": "Principal", "dean": "Dean", "hod_cse": "Head, CSE", "hod_ece": "Head, ECE",
    "teacher": "Assistant Professor, CSE", "teacher_ece": "Associate Professor, ECE",
    "coordinator": "Coordinator", "welfare": "Welfare", "admin_officer": "Administrative",
    "it": "IT Administrator", "unmapped": "Visiting",
}


def _persona_id(client: TestClient, key: str) -> int:
    people = client.get("/api/auth/demo/personas").json()
    want = PERSONAS[key]
    match = [p for p in people if want in (p.get("title") or "")]
    assert match, f"persona {key} not found"
    return match[0]["id"]


class Session_:
    """A logged-in API client that sends the CSRF header automatically."""

    def __init__(self, app, key: str):
        self.c = TestClient(app)
        r = self.c.post("/api/auth/demo/login", json={"user_id": _persona_id(self.c, key)})
        assert r.status_code == 200, r.text
        self.me = self.c.get("/api/me").json()
        self.h = {"x-csrf-token": self.me["csrf_token"]}

    def get(self, path, **kw):
        return self.c.get(path, **kw)

    def post(self, path, json=None, **kw):
        return self.c.post(path, json=json or {}, headers=self.h, **kw)

    def put(self, path, json=None):
        return self.c.put(path, json=json or {}, headers=self.h)

    def patch(self, path, json=None):
        return self.c.patch(path, json=json or {}, headers=self.h)


@pytest.fixture(scope="session")
def login(app):
    cache = {}

    def _login(key: str) -> Session_:
        if key not in cache:
            cache[key] = Session_(app, key)
        return cache[key]
    return _login


def conv_dept(db, cid):
    c = db.get(m.Conversation, cid)
    return c.department_id if c else None


def dept_id(db, code):
    return db.scalar(select(m.Department.id).where(m.Department.code == code))
