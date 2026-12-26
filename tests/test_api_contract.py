import json
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from fakes import VALID_REPORT
from helpers import entries_json, make_pdf

from stores.providers.ProviderInterface import LLMReply

ROOT = Path(__file__).resolve().parents[1]


class FakeLLM:
    def __init__(self):
        self.prompt = None

    async def complete(self, prompt, **_):
        self.prompt = prompt
        return LLMReply(text=json.dumps(VALID_REPORT), provider="fake", model="fake-1")


@pytest.fixture
def client(monkeypatch):
    from main import app
    from stores.LLMFactory import LLMFactory

    fake = FakeLLM()
    monkeypatch.setattr(LLMFactory, "return_provider", lambda self, provider=None: fake)
    c = TestClient(app)
    c.fake = fake
    return c


def test_user_entries_travel_in_the_body_not_the_url():
    from main import app

    op = app.openapi()["paths"]["/api/v1/analyze"]["post"]
    assert not op.get("parameters"), "no query parameters expected"
    body_schema = op["requestBody"]["content"]["multipart/form-data"]["schema"]["$ref"].split("/")[-1]
    props = app.openapi()["components"]["schemas"][body_schema]["properties"]
    assert {"file", "user_entries"} <= set(props)


def test_analyze_pdf_happy_path(client):
    r = client.post(
        "/api/v1/analyze",
        data={"user_entries": entries_json()},
        files={"file": ("cv.pdf", make_pdf(), "application/pdf")},
    )
    assert r.status_code == 200, r.text
    assert "Jane Doe" in client.fake.prompt.user_text
    assert r.json()["report"]["full_evaluation"]["final_fit_score"] == 78


def test_bad_user_entries_is_400_not_500(client):
    r = client.post(
        "/api/v1/analyze",
        data={"user_entries": "{not json"},
        files={"file": ("cv.pdf", make_pdf(), "application/pdf")},
    )
    assert r.status_code == 400


def test_unsupported_type_is_415(client):
    r = client.post(
        "/api/v1/analyze",
        data={"user_entries": entries_json()},
        files={"file": ("cv.zip", b"PK", "application/zip")},
    )
    assert r.status_code == 415


def test_api_and_core_do_not_import_streamlit():
    code = (
        "import sys; sys.path.insert(0, 'src'); import main, services.analyzer; "
        "print('streamlit' in sys.modules)"
    )
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "False"
