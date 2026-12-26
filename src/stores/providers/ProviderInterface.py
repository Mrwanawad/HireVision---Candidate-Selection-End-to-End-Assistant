from abc import ABC, abstractmethod
from dataclasses import dataclass


class ProviderNotConfigured(RuntimeError):
    """The provider is missing an API key or host."""


@dataclass(frozen=True)
class Prompt:
    """Provider-neutral prompt. Each provider turns it into its own message format."""

    system: str
    user_text: str
    image_b64: str | None = None  # JPEG/PNG, base64, for image CVs


@dataclass(frozen=True)
class LLMReply:
    text: str
    provider: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0


class LLMInterface(ABC):
    name: str
    model_id: str

    @abstractmethod
    async def complete(self, prompt: Prompt, max_output_tokens: int = 4096, temp: float = 0.0) -> LLMReply:
        """Return the model's raw JSON text plus token usage."""
