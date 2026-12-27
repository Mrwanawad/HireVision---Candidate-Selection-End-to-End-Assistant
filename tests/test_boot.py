"""The app must boot from a fresh clone: no .env, no API keys."""
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]


def test_health_endpoint_exists():
    from main import app

    r = TestClient(app).get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_settings_need_no_env_file(monkeypatch, tmp_path):
    from config import config

    monkeypatch.setattr(config.Settings, "model_config", {**config.Settings.model_config, "env_file": None})
    for key in ("MISTRAL_API_KEY", "GROQ_API_KEY", "APP_NAME", "LLM_PROVIDER"):
        monkeypatch.delenv(key, raising=False)
    s = config.Settings()
    assert s.LLM_PROVIDER == "nvidia"
    assert s.MISTRAL_API_KEY == ""


def test_app_imports_from_repo_root_with_app_dir():
    # Same import path the Dockerfile uses: uvicorn main:app --app-dir src
    code = "import sys; sys.path.insert(0, 'src'); import main; print(main.app.title)"
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr


def test_unknown_provider_raises_clear_error():
    from config.config import Settings
    from stores.LLMFactory import LLMFactory, UnknownProviderError

    with pytest.raises(UnknownProviderError, match="openai"):
        LLMFactory(Settings(LLM_PROVIDER="openai")).return_provider()


def test_known_providers_build_without_keys():
    from config.config import Settings
    from stores.LLMFactory import LLMFactory

    for name in ("nvidia", "groq", "mistral", "ollama"):
        assert LLMFactory(Settings(LLM_PROVIDER=name, GROQ_API_KEY="x", MISTRAL_API_KEY="x")).return_provider()


def test_retired_groq_model_is_mapped_to_its_replacement():
    from config.config import Settings

    assert Settings(GROQ_MODEL="meta-llama/llama-4-scout-17b-16e-instruct").GROQ_MODEL == "qwen/qwen3.8-27b"


def test_demo_uses_every_other_keyed_provider_as_fallback():
    from config.config import Settings

    s = Settings(DEMO_MODE=True, LLM_PROVIDER="nvidia", NVIDIA_API_KEY="n", GROQ_API_KEY="g",
                 MISTRAL_API_KEY="YOUR-MISTRAL-API-KEY", LLM_FALLBACKS=[])
    assert s.LLM_FALLBACKS == ["groq"]
    assert Settings(DEMO_MODE=False, GROQ_API_KEY="g", LLM_FALLBACKS=[]).LLM_FALLBACKS == []
