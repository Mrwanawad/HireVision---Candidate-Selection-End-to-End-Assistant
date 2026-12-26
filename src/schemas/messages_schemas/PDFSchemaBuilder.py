from models import UserEntries
from schemas.system_prompt_schema import SYSTEM_PROMPT


def build_pdf_messages_schema(cv_text: str, user_entries: UserEntries, provider: str | None = None):
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": f"User Entries:\n{user_entries.model_dump_json()}\nCV Content: {cv_text}",
        },
    ]
