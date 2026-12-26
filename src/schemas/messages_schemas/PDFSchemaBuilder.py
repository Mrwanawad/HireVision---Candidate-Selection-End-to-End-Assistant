from controllers.data.PDFController import PDFController
from models import UserEntries
from schemas.system_prompt_schema import SYSTEM_PROMPT


def build_pdf_messages_schema(file, user_entries: UserEntries, provider: str | None = None):
    pdf_text = PDFController().process_doc(file)
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": f"User Entries:\n{user_entries.model_dump_json()}\nCV Content: {pdf_text}",
        },
    ]
