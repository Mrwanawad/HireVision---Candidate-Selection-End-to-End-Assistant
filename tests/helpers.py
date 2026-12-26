import json

import fitz

ENTRIES = {
    "seniority": "Senior",
    "years_of_exp": 5,
    "job_role": "Backend Engineer",
    "required_skills": ["Python", "FastAPI"],
    "job_description": "Build APIs.",
}


def entries_json(**over) -> str:
    return json.dumps({**ENTRIES, **over})


def make_pdf(text: str = "Jane Doe\nSenior Python developer, 6 years building FastAPI services on PostgreSQL", pad_bytes: int = 0) -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_textbox(fitz.Rect(40, 40, 560, 800), text, fontsize=10)
    return doc.tobytes() + b"\0" * pad_bytes
