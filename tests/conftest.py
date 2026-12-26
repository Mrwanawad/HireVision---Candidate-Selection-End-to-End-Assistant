import os

import pytest

# Tests never read the developer's .env and never call a real LLM.
os.environ.setdefault("LLM_PROVIDER", "groq")

from config import config as _config  # noqa: E402

_config.Settings.model_config["env_file"] = None


@pytest.fixture(autouse=True)
def _fresh_settings(monkeypatch):
    from config.config import get_settings

    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
