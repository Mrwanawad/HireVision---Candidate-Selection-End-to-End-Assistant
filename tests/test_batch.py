import asyncio
import copy
import json

import pytest
from fakes import VALID_REPORT
from fastapi.testclient import TestClient
from helpers import ENTRIES, entries_json, make_pdf

from controllers import CVFile, FileRejected
from models import UserEntries
from services import analyzer
from stores.providers.ProviderInterface import LLMReply


class CountingLLM:
    """Scores each CV by a number in its text and tracks how many calls run at once."""

    name, model_id = "groq", "m"

    def __init__(self):
        self.active = self.peak = 0

    async def complete(self, prompt, **_):
        self.active += 1
        self.peak = max(self.peak, self.active)
        await asyncio.sleep(0.02)
        self.active -= 1
        data = copy.deepcopy(VALID_REPORT)
        data["full_evaluation"]["final_fit_score"] = int(prompt.user_text.split("SCORE=")[1][:2])
        return LLMReply(json.dumps(data), "groq", "m", 10, 10)


def pdf(score):
    return CVFile(f"cv{score}.pdf", "application/pdf", make_pdf(f"Jane Doe SCORE={score}\nSenior Python developer with FastAPI and PostgreSQL"))


@pytest.fixture
def llm(monkeypatch):
    fake = CountingLLM()
    monkeypatch.setattr(analyzer.LLMFactory, "return_provider", lambda self, name=None: fake)
    return fake


async def test_batch_is_ranked_and_bounded(llm, monkeypatch):
    monkeypatch.setenv("BATCH_CONCURRENCY", "2")
    items = await analyzer.analyze_many([pdf(s) for s in (40, 90, 65, 10, 77)], UserEntries(**ENTRIES))
    assert [i.result.report.full_evaluation.final_fit_score for i in items] == [90, 77, 65, 40, 10]
    assert llm.peak == 2


async def test_one_bad_file_does_not_sink_the_batch(llm):
    bad = CVFile("notes.zip", "application/zip", b"PK")
    items = await analyzer.analyze_many([pdf(50), bad], UserEntries(**ENTRIES))
    assert items[0].result and items[1].error and items[1].file_name == "notes.zip"


async def test_batch_size_is_capped(llm, monkeypatch):
    monkeypatch.setenv("BATCH_MAX_FILES", "3")
    with pytest.raises(FileRejected):
        await analyzer.analyze_many([pdf(50)] * 4, UserEntries(**ENTRIES))


async def test_demo_mode_caps_batches_at_five_and_never_stores(llm, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("DATABASE_URL", "sqlite://")
    with pytest.raises(FileRejected):
        await analyzer.analyze_many([pdf(50)] * 6, UserEntries(**ENTRIES))
    items = await analyzer.analyze_many([pdf(50)], UserEntries(**ENTRIES))
    assert items[0].result.id is None


def test_batch_endpoint(llm):
    from main import app

    r = TestClient(app).post(
        "/api/v1/analyze/batch",
        data={"user_entries": entries_json()},
        files=[("files", (c.name, c.data, c.content_type)) for c in (pdf(30), pdf(80))],
    )
    assert r.status_code == 200, r.text
    assert [i["result"]["report"]["full_evaluation"]["final_fit_score"] for i in r.json()] == [80, 30]


def test_demo_mode_always_has_a_daily_cap(monkeypatch):
    from config.config import Settings

    assert Settings(DEMO_MODE=True).DAILY_ANALYSIS_LIMIT == 300
    assert Settings(DEMO_MODE=False).DAILY_ANALYSIS_LIMIT == 0
