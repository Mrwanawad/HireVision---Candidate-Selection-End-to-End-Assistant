"""One entry point for CV analysis, shared by the FastAPI routes and the Streamlit UI."""
import asyncio
import time

import json_repair
from pydantic import BaseModel, ValidationError

from config.config import get_settings
from controllers import CVFile, DataController, DocController, FileRejected, IMGController
from controllers.data.DocController import MIN_TEXT_CHARS, PDF
from models import AnalysisResult, LLMCandidateResponse, Usage, UserEntries
from schemas import build_prompt
from services import storage
from services.guard import check_evidence, find_injections
from services.logs import cost_usd, get_logger
from services.ratelimit import RateLimited, get_limiter
from services.resilience import AllProvidersFailed, complete_with_retries
from stores.LLMFactory import LLMFactory, UnknownProviderError
from stores.providers.ProviderInterface import LLMReply, Prompt, ProviderNotConfigured

log = get_logger()


class InvalidLLMOutput(RuntimeError):
    """The model answered, but not with a usable JSON report."""


def prepare_prompt(cv: CVFile, entries: UserEntries) -> tuple[Prompt, str | None, list[str]]:
    """Validate the upload and build the prompt.

    Returns (prompt, visible cv_text or None for images, injection flags).
    Hidden text (white, microscopic, off-page) is removed before the model sees the CV.
    """
    kind, content_type = DataController().validate(cv)
    if kind == "doc":
        extracted = DocController().extract(cv, content_type)
        flags = [f"Hidden text removed: {h[:160]}" for h in extracted.hidden]
        flags += [f"Instruction aimed at the evaluator: {line}" for line in find_injections(extracted.text)]
        if len(extracted.text) >= MIN_TEXT_CHARS:
            return build_prompt(entries, cv_text=extracted.text), extracted.text, flags
        if content_type != PDF:
            raise FileRejected("No readable text found in the file.")
        # Scanned PDF with no text layer: send page 1 to the vision model instead.
        cv = CVFile(name=cv.name, content_type="image/png", data=DocController().render_first_page_png(cv))
    # Image CVs are read with OCR first: the model then gets text, and every quote can be checked against it.
    # Without Tesseract (or with too little text) the image goes to the vision model instead.
    text = IMGController().ocr_text(cv) if get_settings().OCR_IMAGES else None
    if text and len(text) >= MIN_TEXT_CHARS:
        flags = [f"Instruction aimed at the evaluator: {line}" for line in find_injections(text)]
        return build_prompt(entries, cv_text=text), text, flags
    image_b64 = IMGController().load_img_into_base64_4_llm(cv)
    return build_prompt(entries, image_b64=image_b64), None, []


def parse_report(reply: LLMReply) -> LLMCandidateResponse:
    data = json_repair.loads(reply.text) if reply.text else None
    if not isinstance(data, dict) or not data:
        raise InvalidLLMOutput(f"{reply.provider} returned no JSON object.")
    try:
        return LLMCandidateResponse.model_validate(data)
    except ValidationError as e:
        fields = ", ".join(".".join(map(str, err["loc"])) for err in e.errors()[:5])
        raise InvalidLLMOutput(f"{reply.provider} returned JSON that does not match the schema ({fields}).") from e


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
    prompt, cv_text, injection_flags = prepare_prompt(cv, entries)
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
            injection_flags=injection_flags,
        )
        result.evidence = check_evidence(report, cv_text)
        checked = [q.verified for q in result.evidence if q.verified is not None]
        if checked:
            result.evidence_verified_ratio = round(sum(checked) / len(checked), 2)
            if not all(checked):
                result.warnings.append(f"{checked.count(False)} quoted line(s) were not found in the CV.")
        if not result.evidence:
            result.warnings.append("The model gave no CV quotes for this score.")
        if injection_flags:
            result.warnings.append("The CV contains text aimed at the evaluator; it was ignored or removed.")
        if store and storage.enabled():
            try:
                result.id = await asyncio.to_thread(storage.save_result, cv.data, entries, result)
            except Exception as e:  # never lose the analysis because the database is down
                log.error("save_failed", extra={"error": type(e).__name__})
                result.warnings.append("Result could not be saved.")
        return result

    if len(chain) == 1 and isinstance(last_exc, (ProviderNotConfigured, InvalidLLMOutput)):
        raise last_exc
    raise AllProvidersFailed("LLM provider failed: " + "; ".join(errors)) from last_exc


class BatchItem(BaseModel):
    file_name: str
    result: AnalysisResult | None = None
    error: str | None = None


async def analyze_many(
    cvs: list[CVFile],
    entries: UserEntries,
    provider: str | None = None,
    client_key: str | None = None,
    store: bool = True,
) -> list[BatchItem]:
    """Score several CVs for one job, a few at a time, best match first. One bad file never sinks the batch."""
    settings = get_settings()
    limit = min(settings.BATCH_MAX_FILES, 5) if settings.DEMO_MODE else settings.BATCH_MAX_FILES
    if len(cvs) > limit:
        raise FileRejected(f"Up to {limit} CVs per batch.", 413)
    gate = asyncio.Semaphore(max(1, settings.BATCH_CONCURRENCY))

    async def one(cv: CVFile) -> BatchItem:
        async with gate:
            try:
                return BatchItem(file_name=cv.name, result=await analyze_cv(cv, entries, provider, client_key, store))
            except (FileRejected, RateLimited, AllProvidersFailed, InvalidLLMOutput, ProviderNotConfigured) as e:
                return BatchItem(file_name=cv.name, error=str(e))

    items = await asyncio.gather(*(one(cv) for cv in cvs))
    return sorted(items, key=lambda i: -(i.result.report.full_evaluation.final_fit_score if i.result else -1))
