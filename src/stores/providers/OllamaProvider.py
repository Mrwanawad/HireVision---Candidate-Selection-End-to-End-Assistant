from ollama import AsyncClient

from stores.providers.ProviderInterface import LLMInterface, LLMReply, Prompt


class OllamaProvider(LLMInterface):
    name = "ollama"

    def __init__(self, model: str, host: str = "http://localhost:11434"):
        self.model_id = model
        self.client = AsyncClient(host=host)

    async def complete(self, prompt: Prompt, max_output_tokens: int = 4096, temp: float = 0.0) -> LLMReply:
        user = {"role": "user", "content": prompt.user_text}
        if prompt.image_b64:
            user["images"] = [prompt.image_b64]
        # One non-streamed call that returns the whole JSON, like the other providers.
        resp = await self.client.chat(
            model=self.model_id,
            messages=[{"role": "system", "content": prompt.system}, user],
            format="json",
            options={"temperature": temp, "num_predict": max_output_tokens, "num_ctx": 16384, "seed": 7},
        )
        return LLMReply(
            text=resp.message.content or "",
            provider=self.name,
            model=self.model_id,
            input_tokens=resp.prompt_eval_count or 0,
            output_tokens=resp.eval_count or 0,
        )
