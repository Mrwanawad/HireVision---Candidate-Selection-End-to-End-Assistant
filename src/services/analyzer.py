"""One entry point for CV analysis, shared by the FastAPI routes and the Streamlit UI."""
import time

import json_repair
from pydantic import ValidationError

from controllers import CVFile, DataController, DocController, FileRejected, IMGController
from controllers.data.DocController import MIN_TEXT_CHARS, PDF
from models import AnalysisResult, LLMCandidateResponse, Usage, UserEntries
from schemas import build_prompt
from stores.LLMFactory import LLMFactory
from stores.providers.ProviderInterface import LLMReply, Prompt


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


async def analyze_cv(cv: CVFile, entries: UserEntries, provider: str | None = None) -> AnalysisResult:
    prompt, _cv_text = prepare_prompt(cv, entries)
    llm = LLMFactory().return_provider(provider)

    started = time.perf_counter()
    reply = await llm.complete(prompt)
    latency_ms = int((time.perf_counter() - started) * 1000)

    return AnalysisResult(
        report=parse_report(reply),
        provider=reply.provider,
        model=reply.model,
        latency_ms=latency_ms,
        usage=Usage(input_tokens=reply.input_tokens, output_tokens=reply.output_tokens),
    )
