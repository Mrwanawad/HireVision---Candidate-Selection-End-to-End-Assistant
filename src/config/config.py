from functools import lru_cache
from pathlib import Path
from typing import Dict, List

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_PATH = Path(__file__).resolve().parent.parent.parent / ".env"
# Streamlit Community Cloud checks the repo out under /mount/src: that deployment is the public demo.
# Provider-retired model ids and their replacement, so an old .env or host secret keeps working.
RETIRED_MODELS = {"meta-llama/llama-4-scout-17b-16e-instruct": "qwen/qwen3.8-27b"}  # Groq, 2026-07-17
ON_STREAMLIT_CLOUD = str(Path(__file__).resolve()).startswith("/mount/src/")


class Settings(BaseSettings):
    APP_NAME: str = "HireVision"
    APP_VERSION: str = "0.2.0"

    LLM_PROVIDER: str = "nvidia"

    IMAGE_MAX_SIZE: int = 10
    OCR_IMAGES: bool = True  # read image CVs with Tesseract when installed; else send the image to a vision model
    IMAGES_ALLOWED_TYPES: List[str] = ["image/png", "image/jpg", "image/jpeg"]

    FILE_MAX_SIZE: int = 10
    FILE_ALLOWED_TYPES: List[str] = [
        "text/plain",
        "application/pdf",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ]

    # Keys are optional so the app boots with only the provider you actually use.
    # NVIDIA API Catalog, OpenAI-compatible. Free developer key at build.nvidia.com.
    NVIDIA_MODEL: str = "nvidia/nemotron-3.5-super-vl-120b-a12b"  # vision + JSON
    NVIDIA_API_KEY: str = ""
    NVIDIA_BASE_URL: str = "https://integrate.api.nvidia.com/v1"

    MISTRAL_MODEL: str = "mistral-small-latest"
    MISTRAL_API_KEY: str = ""

    GROQ_MODEL: str = "qwen/qwen3.8-27b"  # vision + JSON mode
    GROQ_API_KEY: str = ""

    OLLAMA_MODEL: str = "gemma3"
    OLLAMA_HOST: str = "http://localhost:11434"

    # Resilience: per-attempt timeout, retries on temporary errors only, then the next provider.
    LLM_TIMEOUT_S: float = 60
    LLM_MAX_RETRIES: int = 2
    LLM_FALLBACKS: List[str] = []  # e.g. ["mistral", "ollama"]

    # Abuse protection. 0 disables a limit.
    RATE_LIMIT_PER_MINUTE: int = 10
    DAILY_ANALYSIS_LIMIT: int = 0

    # Saved results. Empty DATABASE_URL = nothing is stored (the public demo runs this way).
    # Example: postgresql+psycopg://hirevision:hirevision@localhost:5432/hirevision
    DATABASE_URL: str = ""

    # Many CVs at once: processed concurrently, bounded so provider rate limits are respected.
    BATCH_MAX_FILES: int = 20
    BATCH_CONCURRENCY: int = 3

    # Public demo: never stores anything, shows sample CVs, caps files per batch.
    DEMO_MODE: bool = ON_STREAMLIT_CLOUD

    LOG_LEVEL: str = "INFO"
    # USD per 1M tokens (input, output). Check the provider pricing pages before relying on cost logs.
    LLM_PRICES: Dict[str, List[float]] = {
        "meta-llama/llama-4-scout-17b-16e-instruct": [0.11, 0.34],
        "mistral-small-latest": [0.15, 0.60],
    }

    @model_validator(mode="after")
    def _demo_defaults(self):
        model = self.GROQ_MODEL.strip().strip('"').strip("'")
        self.GROQ_MODEL = next((new for old, new in RETIRED_MODELS.items() if old.split("/")[-1] in model), model)
        # The public demo always has a daily cap, even if nobody set one in the host's secrets.
        if self.DEMO_MODE and not self.DAILY_ANALYSIS_LIMIT:
            self.DAILY_ANALYSIS_LIMIT = 300
        # The public demo must not fail because one provider is down: every other provider with a key
        # becomes a fallback unless the host set LLM_FALLBACKS itself.
        if self.DEMO_MODE and not self.LLM_FALLBACKS:
            keys = {"nvidia": self.NVIDIA_API_KEY, "groq": self.GROQ_API_KEY, "mistral": self.MISTRAL_API_KEY}
            self.LLM_FALLBACKS = [name for name, key in keys.items()
                                  if name != self.LLM_PROVIDER.lower() and key and not key.startswith("YOUR-")]
        return self

    model_config = SettingsConfigDict(
        env_file=ENV_PATH if ENV_PATH.exists() else None,
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
