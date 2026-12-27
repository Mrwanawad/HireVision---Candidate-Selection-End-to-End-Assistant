from config.config import Settings, get_settings

SUPPORTED_PROVIDERS = ("nvidia", "groq", "mistral", "ollama")


class UnknownProviderError(ValueError):
    pass


class LLMFactory:
    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()

    def return_provider(self, provider: str | None = None):
        provider = (provider or self.settings.LLM_PROVIDER).strip().lower()
        s = self.settings

        if provider == "nvidia":
            from stores.providers.NvidiaProvider import NvidiaProvider
            return NvidiaProvider(api_key=s.NVIDIA_API_KEY, model_id=s.NVIDIA_MODEL, base_url=s.NVIDIA_BASE_URL)
        if provider == "ollama":
            from stores.providers.OllamaProvider import OllamaProvider
            return OllamaProvider(model=s.OLLAMA_MODEL, host=s.OLLAMA_HOST)
        if provider == "mistral":
            from stores.providers.MistralProvider import MistralAIProvider
            return MistralAIProvider(api_key=s.MISTRAL_API_KEY, model_id=s.MISTRAL_MODEL)
        if provider == "groq":
            from stores.providers.GroqProvider import GroqProvider
            return GroqProvider(api_key=s.GROQ_API_KEY, model_id=s.GROQ_MODEL)

        raise UnknownProviderError(
            f"Unknown LLM_PROVIDER '{provider}'. Use one of: {', '.join(SUPPORTED_PROVIDERS)}."
        )
