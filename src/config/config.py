from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_PATH = Path(__file__).resolve().parent.parent.parent / ".env"


class Settings(BaseSettings):
    APP_NAME: str = "HireVision"
    APP_VERSION: str = "0.2.0"

    LLM_PROVIDER: str = "groq"

    IMAGE_MAX_SIZE: int = 10
    IMAGES_ALLOWED_TYPES: List[str] = ["image/png", "image/jpg", "image/jpeg"]

    FILE_MAX_SIZE: int = 10
    FILE_ALLOWED_TYPES: List[str] = [
        "text/plain",
        "application/pdf",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ]

    # Keys are optional so the app boots with only the provider you actually use.
    MISTRAL_MODEL: str = "mistral-small-latest"
    MISTRAL_API_KEY: str = ""

    GROQ_MODEL: str = "meta-llama/llama-4-scout-17b-16e-instruct"
    GROQ_API_KEY: str = ""

    OLLAMA_MODEL: str = "gemma3"
    OLLAMA_HOST: str = "http://localhost:11434"

    model_config = SettingsConfigDict(
        env_file=ENV_PATH if ENV_PATH.exists() else None,
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
