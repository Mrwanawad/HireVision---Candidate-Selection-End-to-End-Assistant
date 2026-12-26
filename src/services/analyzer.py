"""One entry point for CV analysis, shared by the FastAPI routes and the Streamlit UI."""
import asyncio
import time

import json_repair
from pydantic import ValidationError

from config.config import get_settings
from controllers import CVFile, DataController, DocController, FileRejected, IMGController
from controllers.data.DocController import MIN_TEXT_CHARS, PDF
from models import AnalysisResult, LLMCandidateResponse, Usage, UserEntries
from schemas import build_prompt
from services import storage
from services.logs import cost_usd, get_logger
from services.ratelimit import get_limiter
from services.resilience import AllProvidersFailed, complete_with_retries
from stores.LLMFactory import LLMFactory, UnknownProviderError
from stores.providers.ProviderInterface import LLMReply, Prompt, ProviderNotConfigured

log = get_logger()


class InvalidLLMOutput(RuntimeError):
    """The model answered, but not with a usable JSON report."""


def prepare_prompt(cv: CVFile, entries: UserEntries) -> tuple[Prompt, str | None]:
    """Validate the upload and turn it into a prompt. Returns (prompt, cv_text or None for images)."""
    kind, content_type = DataController().validate(cv)
    if kind == "doc":
        text = DocController().extract_text(cv, content_type)
        if len(text) >= MIN_TEXT_CHARS:
            return build_prompt(entries, cv_text=text), text
        if content_type != PDF:
            raise FileRejected("No readable text found in the file.")
        # Scanned PDF with no text layer: send page 1 to the vision model instead.
        cv = CVFile(name=cv.name, content_type="image/png", data=DocController().render_first_page_png(cv))
    image_b64 = IMGController().load_img_into_base64_4_llm(cv)
    return build_prompt(entries, image_b64=image_b64), None


def parse_report(reply: LLMReply) -> LLMCandidateResponse:
    data = json_repair.loads(reply.text) if reply.text else None
    if not isinstance(data, dict) or not data:
        raise InvalidLLMOutput(f"{reply.provider} returned no JSON object.")
    try:
        return LLMCandidateResponse.model_validate(data)
    except ValidationError as e:
        raise InvalidLLMOutput(f"{reply.provider} returned JSON that does not match the schema.") from e


def provider_chain(primary: str | None = None) -> list[str]:
    settings = get_settings()
    names = [primary or settings.LLM_PROVIDER, *settings.LLM_FALLBACKS]
    return list(dict.fromkeys(n.strip().lower() for n in names if n and n.strip()))


async def analyze_cv(
    cv: CVFile,
    entries: UserEntries,
    provider: str | None = None,
    client_key: str | None = None,
    store: bool = True,
) -> AnalysisResult:
    """Validate, prompt, call the provider chain, and return a validated report.

    client_key (an IP or session id) turns on rate limiting for that caller.
    """
    if client_key is not None:
        get_limiter().check(client_key)

    settings = get_settings()
    prompt, _cv_text = prepare_prompt(cv, entries)
    chain = provider_chain(provider)
    errors: list[str] = []
    last_exc: Exception | None = None
    started = time.perf_counter()

    for i, name in enumerate(chain):
        try:
            llm = LLMFactory().return_provider(name)
            reply = await complete_with_retries(llm, prompt, settings.LLM_TIMEOUT_S, settings.LLM_MAX_RETRIES)
            report = parse_report(reply)
        except UnknownProviderError:
            raise  # a config mistake, not an outage
        except ProviderNotConfigured as e:
            last_exc = e
            errors.append(f"{name}: {e}")
            continue
        except Exception as e:  # provider down, bad output, auth error: try the next one
            last_exc = e
            errors.append(f"{name}: {type(e).__name__}")
            log.warning("provider_failed", extra={"provider": name, "error": type(e).__name__,
                                                  "fallback": i + 1 < len(chain)})
            continue

        latency_ms = int((time.perf_counter() - started) * 1000)
        cost = cost_usd(reply.model, reply.input_tokens, reply.output_tokens)
        log.info("analysis", extra={"provider": reply.provider, "model": reply.model, "latency_ms": latency_ms,
                                    "input_tokens": reply.input_tokens, "output_tokens": reply.output_tokens,
                                    "cost_usd": cost, "fallbacks_used": i, "score": report.full_evaluation.final_fit_score})
        result = AnalysisResult(
            report=report,
            provider=reply.provider,
            model=reply.model,
            latency_ms=latency_ms,
            usage=Usage(input_tokens=reply.input_tokens, output_tokens=reply.output_tokens, cost_usd=cost),
            warnings=[f"Primary provider failed, answered by {reply.provider}."] if i else [],
        )
        if store and storage.enabled():
            try:
                result.id = await asyncio.to_thread(storage.save_result, cv.data, entries, result)
            except Exception as e:  # never lose the analysis because the database is down
                log.error("save_failed", extra={"error": type(e).__name__})
                result.warnings.append("Result could not be saved.")
        return result

    if len(chain) == 1 and last_exc is not None:
        raise last_exc
    raise AllProvidersFailed("Every LLM provider failed: " + "; ".join(errors))
