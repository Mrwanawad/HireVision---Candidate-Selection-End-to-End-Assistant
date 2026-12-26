"""One entry point for CV analysis, shared by the FastAPI routes and the Streamlit UI."""
import inspect

from controllers import CVFile, DataController, DocController
from controllers.data.DocController import MIN_TEXT_CHARS, PDF
from models import UserEntries
from schemas import build_img_messages_schema, build_pdf_messages_schema
from stores.LLMFactory import LLMFactory


async def analyze_cv(cv: CVFile, entries: UserEntries, provider: str | None = None):
    kind, content_type = DataController().validate(cv)

    if kind == "doc":
        text = DocController().extract_text(cv, content_type)
        if len(text) < MIN_TEXT_CHARS and content_type == PDF:
            # Scanned PDF with no text layer: let the vision model read page 1.
            png = DocController().render_first_page_png(cv)
            cv, kind = CVFile(name=cv.name, content_type="image/png", data=png), "img"
        elif not text:
            from controllers import FileRejected

            raise FileRejected("No text found in the file.")

    if kind == "img":
        messages = build_img_messages_schema(img=cv, user_entries=entries, provider=provider)
    else:
        messages = build_pdf_messages_schema(cv_text=text, user_entries=entries, provider=provider)

    llm = LLMFactory().return_provider(provider)
    result = llm.analyze_cv(messages=messages)
    return await result if inspect.isawaitable(result) else result
