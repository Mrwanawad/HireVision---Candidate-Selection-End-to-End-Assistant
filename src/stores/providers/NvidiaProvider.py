from openai import AsyncOpenAI, BadRequestError

from stores.providers.ProviderInterface import LLMInterface, LLMReply, Prompt, ProviderNotConfigured


class NvidiaProvider(LLMInterface):
    """NVIDIA API Catalog (build.nvidia.com). The endpoint is OpenAI-compatible, so the OpenAI SDK talks to it."""

    name = "nvidia"

    def __init__(self, api_key: str, model_id: str, base_url: str = "https://integrate.api.nvidia.com/v1"):
        self.model_id = model_id
        # Retries and timeouts are handled once, in services.analyzer, for every provider.
        ok = api_key and not api_key.startswith("YOUR-")
        self.client = AsyncOpenAI(api_key=api_key, base_url=base_url, max_retries=0) if ok else None

    async def complete(self, prompt: Prompt, max_output_tokens: int = 4096, temp: float = 0.0) -> LLMReply:
        if self.client is None:
            raise ProviderNotConfigured("NVIDIA_API_KEY is not set.")
        user: str | list = prompt.user_text
        if prompt.image_b64:
            user = [
                {"type": "text", "text": prompt.user_text},
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{prompt.image_b64}"}},
            ]
        args = dict(
            model=self.model_id,
            messages=[{"role": "system", "content": prompt.system}, {"role": "user", "content": user}],
            max_tokens=max_output_tokens,
            temperature=temp,
            seed=7,
            # Reasoning models (Nemotron, Qwen) think first by default and can spend the whole token budget
            # on it; instruct mode returns the JSON alone. Models without the switch ignore the kwarg.
            extra_body={"chat_template_kwargs": {"enable_thinking": False}},
        )
        try:
            resp = await self.client.chat.completions.create(**args, response_format={"type": "json_object"})
        except BadRequestError as e:
            # Some catalog models reject response_format; the prompt still asks for JSON and the output is validated.
            if "response_format" not in str(e).lower() and "json" not in str(e).lower():
                raise
            resp = await self.client.chat.completions.create(**args)
        usage = resp.usage
        return LLMReply(
            text=strip_think(resp.choices[0].message.content or ""),
            provider=self.name,
            model=self.model_id,
            input_tokens=getattr(usage, "prompt_tokens", 0) or 0,
            output_tokens=getattr(usage, "completion_tokens", 0) or 0,
        )


def strip_think(text: str) -> str:
    """Reasoning models may prefix the answer with a <think> block; keep only what follows it."""
    if "</think>" in text:
        return text.split("</think>", 1)[1].strip()
    return text
