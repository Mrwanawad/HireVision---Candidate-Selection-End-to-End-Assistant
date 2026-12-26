import asyncio
import json
import logging

import httpx
import pytest
from fakes import VALID_REPORT
from helpers import ENTRIES, entries_json, make_pdf

from controllers import CVFile
from models import UserEntries
from services import analyzer
from services.ratelimit import RateLimited, RateLimiter
from services.resilience import AllProvidersFailed, complete_with_retries, is_transient
from stores.providers.ProviderInterface import LLMReply, Prompt


class Status(Exception):
    def __init__(self, code):
        super().__init__(f"HTTP {code}")
        self.status_code = code


class ScriptedLLM:
    """Raises the scripted errors in order, then answers."""

    def __init__(self, name, script, text=None, delay=0):
        self.name, self.model_id = name, f"{name}-model"
        self.script, self.calls, self.delay = list(script), 0, delay
        self.text = json.dumps(VALID_REPORT) if text is None else text

    async def complete(self, prompt, **_):
        self.calls += 1
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.script:
            raise self.script.pop(0)
        return LLMReply(text=self.text, provider=self.name, model=self.model_id, input_tokens=1000, output_tokens=200)


PROMPT = Prompt("s", "u")


@pytest.mark.parametrize(
    "exc,expected",
    [
        (Status(429), True),
        (Status(503), True),
        (asyncio.TimeoutError(), True),
        (httpx.ConnectError("down"), True),
        (Status(401), False),
        (Status(400), False),
        (ValueError("bad"), False),
    ],
)
def test_only_temporary_errors_are_transient(exc, expected):
    assert is_transient(exc) is expected


async def test_retries_temporary_errors_then_succeeds():
    llm = ScriptedLLM("groq", [Status(429), Status(503)])
    reply = await complete_with_retries(llm, PROMPT, timeout_s=5, max_retries=2, base_delay=0)
    assert reply.provider == "groq" and llm.calls == 3


async def test_does_not_retry_permanent_errors():
    llm = ScriptedLLM("groq", [Status(401)])
    with pytest.raises(Status):
        await complete_with_retries(llm, PROMPT, timeout_s=5, max_retries=3, base_delay=0)
    assert llm.calls == 1


async def test_timeout_is_enforced_and_retried():
    llm = ScriptedLLM("groq", [], delay=0.2)
    with pytest.raises(asyncio.TimeoutError):
        await complete_with_retries(llm, PROMPT, timeout_s=0.05, max_retries=1, base_delay=0)
    assert llm.calls == 2


def _use(monkeypatch, **llms):
    monkeypatch.setattr(analyzer.LLMFactory, "return_provider", lambda self, name=None: llms[name])


async def test_falls_back_to_next_provider(monkeypatch):
    monkeypatch.setenv("LLM_FALLBACKS", '["mistral"]')
    monkeypatch.setenv("LLM_MAX_RETRIES", "0")
    groq, mistral = ScriptedLLM("groq", [Status(500)]), ScriptedLLM("mistral", [])
    _use(monkeypatch, groq=groq, mistral=mistral)

    result = await analyzer.analyze_cv(CVFile("cv.pdf", "application/pdf", make_pdf()), UserEntries(**ENTRIES))
    assert result.provider == "mistral"
    assert result.warnings


async def test_falls_back_on_unusable_output(monkeypatch):
    monkeypatch.setenv("LLM_FALLBACKS", '["mistral"]')
    _use(monkeypatch, groq=ScriptedLLM("groq", [], text="no json here"), mistral=ScriptedLLM("mistral", []))
    result = await analyzer.analyze_cv(CVFile("cv.pdf", "application/pdf", make_pdf()), UserEntries(**ENTRIES))
    assert result.provider == "mistral"


async def test_all_providers_failing_is_one_clear_error(monkeypatch):
    monkeypatch.setenv("LLM_FALLBACKS", '["mistral"]')
    monkeypatch.setenv("LLM_MAX_RETRIES", "0")
    _use(monkeypatch, groq=ScriptedLLM("groq", [Status(500)]), mistral=ScriptedLLM("mistral", [Status(401)]))
    with pytest.raises(AllProvidersFailed, match="groq.*mistral"):
        await analyzer.analyze_cv(CVFile("cv.pdf", "application/pdf", make_pdf()), UserEntries(**ENTRIES))


async def test_logs_latency_tokens_and_cost(monkeypatch):
    from services.logs import JsonFormatter, get_logger

    lines = []
    handler = logging.Handler()
    handler.emit = lambda record: lines.append(json.loads(JsonFormatter().format(record)))
    get_logger().addHandler(handler)
    monkeypatch.setenv("LLM_PRICES", '{"groq-model": [0.5, 1.0]}')
    _use(monkeypatch, groq=ScriptedLLM("groq", []))
    try:
        result = await analyzer.analyze_cv(CVFile("cv.pdf", "application/pdf", make_pdf()), UserEntries(**ENTRIES))
    finally:
        get_logger().removeHandler(handler)

    summary = next(line for line in lines if line["event"] == "analysis")
    assert summary["input_tokens"] == 1000 and summary["output_tokens"] == 200
    assert summary["cost_usd"] == pytest.approx(0.0007)
    assert "latency_ms" in summary
    assert result.usage.cost_usd == pytest.approx(0.0007)


def test_rate_limiter_per_minute_and_per_day():
    now = [1000.0]
    rl = RateLimiter(per_minute=2, per_day=3, clock=lambda: now[0])
    rl.check("a")
    rl.check("a")
    with pytest.raises(RateLimited):
        rl.check("a")
    rl.check("b")  # other callers unaffected
    now[0] += 61
    with pytest.raises(RateLimited, match="Daily"):
        rl.check("a")


def test_api_returns_429_with_retry_after(monkeypatch):
    from fastapi.testclient import TestClient

    from main import app
    from services import ratelimit

    monkeypatch.setattr(ratelimit, "_limiter", RateLimiter(per_minute=1))
    _use(monkeypatch, groq=ScriptedLLM("groq", []))
    c = TestClient(app)
    send = lambda: c.post(  # noqa: E731
        "/api/v1/analyze",
        data={"user_entries": entries_json()},
        files={"file": ("cv.pdf", make_pdf(), "application/pdf")},
    )
    assert send().status_code == 200
    r = send()
    assert r.status_code == 429 and int(r.headers["Retry-After"]) > 0


@pytest.fixture(autouse=True)
def _reset_limiter(monkeypatch):
    from services import ratelimit

    monkeypatch.setattr(ratelimit, "_limiter", None)


async def test_single_provider_auth_failure_is_a_503_not_a_500(monkeypatch):
    from fastapi.testclient import TestClient

    from main import app

    _use(monkeypatch, groq=ScriptedLLM("groq", [Status(401)]))
    r = TestClient(app).post(
        "/api/v1/analyze",
        data={"user_entries": entries_json()},
        files={"file": ("cv.pdf", make_pdf(), "application/pdf")},
    )
    assert r.status_code == 503 and "groq" in r.json()["detail"]


async def test_placeholder_key_counts_as_not_configured():
    from stores.providers.GroqProvider import GroqProvider
    from stores.providers.ProviderInterface import ProviderNotConfigured

    with pytest.raises(ProviderNotConfigured):
        await GroqProvider(api_key="YOUR-GROQ-API-KEY", model_id="m").complete(PROMPT)
