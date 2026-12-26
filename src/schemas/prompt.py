from models import UserEntries
from schemas.system_prompt_schema import SYSTEM_PROMPT
from stores.providers.ProviderInterface import Prompt


def build_prompt(entries: UserEntries, cv_text: str | None = None, image_b64: str | None = None) -> Prompt:
    parts = [f"JOB REQUIREMENTS:\n{entries.model_dump_json(indent=2)}"]
    if cv_text is not None:
        parts.append(f"CV CONTENT:\n{cv_text}")
    else:
        parts.append("CV CONTENT: provided as the attached image.")
    return Prompt(system=SYSTEM_PROMPT, user_text="\n\n".join(parts), image_b64=image_b64)
