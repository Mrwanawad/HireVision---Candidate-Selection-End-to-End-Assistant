"""One entry point for CV analysis, shared by the FastAPI routes and the Streamlit UI."""
import inspect

from controllers.DataController import CVFile, DataController
from models import UserEntries
from schemas import build_img_messages_schema, build_pdf_messages_schema
from stores.LLMFactory import LLMFactory


class UnsupportedFile(ValueError):
    pass


async def analyze_cv(cv: CVFile, entries: UserEntries, provider: str | None = None):
    kind = DataController().get_data_type(cv.content_type)
    if kind is None:
        raise UnsupportedFile(f"File type '{cv.content_type}' is not supported.")

    if kind == "img":
        messages = build_img_messages_schema(img=cv, user_entries=entries, provider=provider)
    else:
        messages = build_pdf_messages_schema(file=cv, user_entries=entries, provider=provider)

    llm = LLMFactory().return_provider(provider)
    result = llm.analyze_cv(messages=messages)
    return await result if inspect.isawaitable(result) else result
