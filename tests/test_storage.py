import json
import os

import pytest
from fakes import VALID_REPORT
from fastapi.testclient import TestClient
from helpers import entries_json, make_pdf

from services import analyzer, storage
from stores.providers.ProviderInterface import LLMReply

# CI also runs this file against a real Postgres service via TEST_DATABASE_URL.
DB_URL = os.environ.get("TEST_DATABASE_URL", "sqlite://")


class OkLLM:
    name, model_id = "groq", "groq-model"

    async def complete(self, prompt, **_):
        return LLMReply(json.dumps(VALID_REPORT), "groq", "groq-model", 1000, 200)


@pytest.fixture
def client(monkeypatch):
    from main import app

    monkeypatch.setattr(analyzer.LLMFactory, "return_provider", lambda self, name=None: OkLLM())
    return TestClient(app)


def post(client, pdf=None):
    return client.post(
        "/api/v1/analyze",
        data={"user_entries": entries_json()},
        files={"file": ("cv.pdf", pdf or make_pdf(), "application/pdf")},
    )


def test_nothing_is_stored_without_database_url(client):
    r = post(client)
    assert r.status_code == 200 and r.json()["id"] is None
    assert client.get("/api/v1/analyses").status_code == 404


def test_results_are_saved_and_listed(client, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", DB_URL)
    pdf = make_pdf()
    r = post(client, pdf)
    result_id = r.json()["id"]
    assert result_id

    listed = client.get("/api/v1/analyses").json()
    assert any(row["id"] == result_id and row["final_fit_score"] == 78 for row in listed)

    row = client.get(f"/api/v1/analyses/{result_id}").json()
    assert row["report"]["one_line_summary"] == VALID_REPORT["one_line_summary"]


def test_the_cv_file_itself_is_never_stored(client, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", DB_URL)
    pdf = make_pdf("Jane Doe\nSecret phone +1 555 0100\nSenior Python developer with FastAPI and PostgreSQL")
    result_id = post(client, pdf).json()["id"]
    from sqlalchemy.orm import Session

    with Session(storage.get_engine(DB_URL)) as s:
        rec = s.get(storage.AnalysisRecord, result_id)
        stored = json.dumps({c.name: str(getattr(rec, c.name)) for c in rec.__table__.columns})
    assert "555 0100" not in stored
    assert len(rec.cv_sha256) == 64


def test_database_outage_does_not_lose_the_analysis(client, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://nobody:x@127.0.0.1:1/none")
    r = post(client)
    assert r.status_code == 200
    assert "could not be saved" in " ".join(r.json()["warnings"])
