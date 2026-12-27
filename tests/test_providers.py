import json
from types import SimpleNamespace as NS

import pytest
from fakes import VALID_REPORT, Recorder, openai_style_response
from helpers import ENTRIES, make_pdf

from controllers import CVFile
from models import AnalysisResult, UserEntries
from services import analyzer
from stores.providers.GroqProvider import GroqProvider
from stores.providers.MistralProvider import MistralAIProvider
from stores.providers.NvidiaProvider import NvidiaProvider
from stores.providers.OllamaProvider import OllamaProvider
from stores.providers.ProviderInterface import Prompt, ProviderNotConfigured


def groq_with(result):
    p = GroqProvider(api_key="k", model_id="m")
    rec = Recorder(result)
    p.client = NS(chat=NS(completions=NS(create=rec)))
    return p, rec


def nvidia_with(result):
    p = NvidiaProvider(api_key="k", model_id="m")
    rec = Recorder(result)
    p.client = NS(chat=NS(completions=NS(create=rec)))
    return p, rec


def mistral_with(result):
    p = MistralAIProvider(api_key="k", model_id="m")
    rec = Recorder(result)
    p.client = NS(chat=NS(complete_async=rec))
    return p, rec


def ollama_with(text=None):
    p = OllamaProvider(model="gemma3")
    text = json.dumps(VALID_REPORT) if text is None else text
    rec = Recorder(NS(message=NS(content=text), prompt_eval_count=900, eval_count=250))

    async def chat(**kw):
        return await rec(**kw)

    p.client = NS(chat=chat)
    return p, rec


PROVIDERS = {
    "nvidia": lambda: nvidia_with(openai_style_response()),
    "groq": lambda: groq_with(openai_style_response()),
    "mistral": lambda: mistral_with(openai_style_response()),
    "ollama": lambda: ollama_with(),
}


@pytest.mark.parametrize("name", PROVIDERS)
async def test_every_provider_returns_the_same_validated_result(name, monkeypatch):
    provider, rec = PROVIDERS[name]()
    monkeypatch.setattr(analyzer.LLMFactory, "return_provider", lambda self, p=None: provider)

    cv = CVFile("cv.pdf", "application/pdf", make_pdf())
    result = await analyzer.analyze_cv(cv, UserEntries(**ENTRIES))

    assert isinstance(result, AnalysisResult)
    assert result.provider == name
    assert result.report.full_evaluation.final_fit_score == 78
    assert result.usage.input_tokens > 0 and result.usage.output_tokens > 0
    assert len(rec.calls) == 1


@pytest.mark.parametrize("name", PROVIDERS)
async def test_every_provider_sends_images_in_its_own_format(name):
    provider, rec = PROVIDERS[name]()
    await provider.complete(Prompt(system="s", user_text="u", image_b64="QUJD"))
    user = rec.calls[0]["messages"][-1]
    if name == "ollama":
        assert user["images"] == ["QUJD"]
    else:
        assert any(part["type"] == "image_url" for part in user["content"])


async def test_non_json_output_is_a_clear_error(monkeypatch):
    provider, _ = groq_with(openai_style_response(text="Sorry, I cannot help."))
    monkeypatch.setattr(analyzer.LLMFactory, "return_provider", lambda self, p=None: provider)
    with pytest.raises(analyzer.InvalidLLMOutput):
        await analyzer.analyze_cv(CVFile("cv.pdf", "application/pdf", make_pdf()), UserEntries(**ENTRIES))


async def test_missing_api_key_is_a_clear_error():
    with pytest.raises(ProviderNotConfigured, match="GROQ_API_KEY"):
        await GroqProvider(api_key="", model_id="m").complete(Prompt("s", "u"))
    with pytest.raises(ProviderNotConfigured, match="MISTRAL_API_KEY"):
        await MistralAIProvider(api_key="", model_id="m").complete(Prompt("s", "u"))


def test_api_maps_llm_failures_to_5xx(monkeypatch):
    from fastapi.testclient import TestClient
    from helpers import entries_json

    from main import app

    provider, _ = groq_with(openai_style_response(text="not json"))
    monkeypatch.setattr(analyzer.LLMFactory, "return_provider", lambda self, p=None: provider)
    r = TestClient(app).post(
        "/api/v1/analyze",
        data={"user_entries": entries_json()},
        files={"file": ("cv.pdf", make_pdf(), "application/pdf")},
    )
    assert r.status_code == 502


async def test_nvidia_drops_a_reasoning_block_before_the_json():
    text = "<think>weighing the CV</think>" + json.dumps(VALID_REPORT)
    provider, _ = nvidia_with(openai_style_response(text=text))
    reply = await provider.complete(Prompt("s", "u"))
    assert json.loads(reply.text)["full_evaluation"]["final_fit_score"] == 78


async def test_nvidia_without_key_says_which_key():
    with pytest.raises(ProviderNotConfigured, match="NVIDIA_API_KEY"):
        await NvidiaProvider(api_key="", model_id="m").complete(Prompt("s", "u"))
