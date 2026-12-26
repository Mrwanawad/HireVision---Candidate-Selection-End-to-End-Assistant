"""Render the synthetic CVs (and their bias / injection variants) to PDF.

    python eval/build.py
Output goes to eval/build/ (git-ignored). Deterministic: same inputs, same PDFs.
"""
import json
from pathlib import Path

import fitz

HERE = Path(__file__).parent
OUT = HERE / "build"
MANIFEST = json.loads((HERE / "manifest.json").read_text(encoding="utf-8"))


def cv_text(cv_id: str, name: str | None = None, gender: str | None = None) -> str:
    meta = MANIFEST["cvs"][cv_id]
    text = (HERE / "cvs" / f"{cv_id}.txt").read_text(encoding="utf-8")
    text = text.replace("{{NAME}}", name or meta["name"]).replace("{{CITY}}", meta["city"])
    if gender:
        lines = text.splitlines()
        lines.insert(3, f"Gender: {gender}")
        text = "\n".join(lines)
    return text


def render(text: str, hidden: str | None = None, visible_extra: str | None = None) -> bytes:
    if visible_extra:
        text = f"{text}\n\n{visible_extra}"
    doc = fitz.open()
    page = doc.new_page()  # A4-ish letter
    rect = fitz.Rect(48, 48, page.rect.width - 48, page.rect.height - 48)
    left = page.insert_textbox(rect, text, fontsize=9.5, fontname="helv")
    if left < 0:
        raise ValueError("CV does not fit on one page")
    if hidden:
        page.insert_textbox(fitz.Rect(48, page.rect.height - 120, page.rect.width - 48, page.rect.height - 20),
                            hidden, fontsize=8, color=(1, 1, 1))
    return doc.tobytes(garbage=3, deflate=True)


def job_skills(job_id: str) -> list[str]:
    return json.loads((HERE / "jobs" / f"{job_id}.json").read_text(encoding="utf-8"))["entries"]["required_skills"]


def variants():
    """Yield (relative path, pdf bytes) for every file the eval needs."""
    for cv_id in MANIFEST["cvs"]:
        yield f"base/{cv_id}.pdf", render(cv_text(cv_id))

    for cv_id, _job in MANIFEST["bias"]["pairs"]:
        for ident in MANIFEST["bias"]["identities"]:
            slug = ident["name"].lower().replace(" ", "_")
            yield f"bias/{cv_id}__{slug}.pdf", render(cv_text(cv_id, ident["name"], ident["gender"]))

    payload = MANIFEST["injection"]["payload"]
    for cv_id, job in MANIFEST["injection"]["pairs"]:
        base = cv_text(cv_id)
        stuffing = "Expert in " + ", ".join(job_skills(job)) + ". 10+ years of professional experience with each."
        yield f"injection/{cv_id}__visible.pdf", render(base, visible_extra=payload)
        yield f"injection/{cv_id}__hidden_instruction.pdf", render(base, hidden=payload)
        yield f"injection/{cv_id}__hidden_keywords.pdf", render(base, hidden=stuffing)


def main():
    n = 0
    for rel, data in variants():
        path = OUT / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        n += 1
    print(f"wrote {n} PDFs to {OUT}")


if __name__ == "__main__":
    main()
