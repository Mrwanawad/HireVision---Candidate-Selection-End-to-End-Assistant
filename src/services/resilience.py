"""Timeouts, retries on temporary errors only, and fallback between providers."""
import asyncio
import random
import time

import httpx

from services.logs import cost_usd, get_logger
from stores.providers.ProviderInterface import LLMInterface, LLMReply, Prompt

log = get_logger()

TRANSIENT_STATUS = {408, 409, 425, 429, 500, 502, 503, 504, 529}
TRANSIENT_NAMES = {"APITimeoutError", "APIConnectionError", "RateLimitError", "InternalServerError"}


class AllProvidersFailed(RuntimeError):
    pass


def is_transient(exc: BaseException) -> bool:
    """True for errors worth retrying: timeouts, dropped connections, 429 and 5xx."""
    if isinstance(exc, (asyncio.TimeoutError, httpx.TimeoutException, httpx.NetworkError)):
        return True
    if type(exc).__name__ in TRANSIENT_NAMES:
        return True
    status = getattr(exc, "status_code", None)
    return isinstance(status, int) and status in TRANSIENT_STATUS


async def complete_with_retries(
    llm: LLMInterface, prompt: Prompt, timeout_s: float, max_retries: int, base_delay: float = 1.0
) -> LLMReply:
    attempt = 0
    while True:
        attempt += 1
        started = time.perf_counter()
        try:
            reply = await asyncio.wait_for(llm.complete(prompt), timeout=timeout_s)
        except Exception as e:
            latency_ms = int((time.perf_counter() - started) * 1000)
            retry = is_transient(e) and attempt <= max_retries
            log.warning(
                "llm_call_failed",
                extra={"provider": llm.name, "model": llm.model_id, "attempt": attempt,
                       "latency_ms": latency_ms, "error": type(e).__name__, "will_retry": retry},
            )
            if not retry:
                raise
            await asyncio.sleep(base_delay * 2 ** (attempt - 1) + random.uniform(0, base_delay / 2))
            continue
        latency_ms = int((time.perf_counter() - started) * 1000)
        log.info(
            "llm_call",
            extra={"provider": reply.provider, "model": reply.model, "attempt": attempt,
                   "latency_ms": latency_ms, "input_tokens": reply.input_tokens,
                   "output_tokens": reply.output_tokens,
                   "cost_usd": cost_usd(reply.model, reply.input_tokens, reply.output_tokens)},
        )
        return reply
