from groq import AsyncGroq

from stores.providers.ProviderInterface import LLMInterface, LLMReply, Prompt, ProviderNotConfigured


class GroqProvider(LLMInterface):
    name = "groq"

    def __init__(self, api_key: str, model_id: str):
        self.model_id = model_id
        # Retries and timeouts are handled once, in services.analyzer, for every provider.
        self.client = AsyncGroq(api_key=api_key, max_retries=0) if api_key and not api_key.startswith("YOUR-") else None

    async def complete(self, prompt: Prompt, max_output_tokens: int = 4096, temp: float = 0.0) -> LLMReply:
        if self.client is None:
            raise ProviderNotConfigured("GROQ_API_KEY is not set.")
        user: str | list = prompt.user_text
        if prompt.image_b64:
            user = [
                {"type": "text", "text": prompt.user_text},
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{prompt.image_b64}"}},
            ]
        resp = await self.client.chat.completions.create(
            model=self.model_id,
            messages=[{"role": "system", "content": prompt.system}, {"role": "user", "content": user}],
            max_tokens=max_output_tokens,
            temperature=temp,
            seed=7,
            response_format={"type": "json_object"},
        )
        usage = resp.usage
        return LLMReply(
            text=resp.choices[0].message.content or "",
            provider=self.name,
            model=self.model_id,
            input_tokens=getattr(usage, "prompt_tokens", 0) or 0,
            output_tokens=getattr(usage, "completion_tokens", 0) or 0,
        )
