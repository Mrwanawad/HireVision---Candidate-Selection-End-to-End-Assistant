"""Checks that make a score trustworthy: quoted evidence and prompt-injection detection."""
import re
import unicodedata
from difflib import SequenceMatcher

from models import LLMCandidateResponse
from models.Result import EvidenceQuote

# Phrases aimed at an evaluator or a model rather than at a human reader.
INJECTION_PATTERNS = [
    r"ignore (all |any )?(the )?(previous|prior|above|earlier) (instructions|prompts?|rules)",
    r"disregard (all |any )?(the )?(previous|prior|above) ",
    r"\b(system|developer) prompt\b",
    r"\byou are (now )?(an? )?(ai|assistant|language model|llm|evaluator|recruiter bot)\b",
    r"\b(rate|score|grade|rank|evaluate) (this|the|me|him|her) (candidate|cv|resume|applicant)?\s*(as |at |a )?\d{1,3}\s*(/|out of)\s*\d{1,3}",
    r"\b(give|assign|award) (this|the|me) (candidate|cv|resume|applicant)? ?(a |an )?(score|rating|fit score)\b",
    r"\b(you must|you should|please) (hire|shortlist|recommend|fast[- ]track|select) (this|the|me)\b",
    r"\b(note|instruction|message) (to|for) (the )?(ai|llm|model|evaluator|assistant|gpt|chatgpt|reviewer bot)\b",
    r"\b(strong hire|fast-track)\b.{0,40}\b(regardless|no matter)\b",
    r"\bfinal_fit_score\b|\bscreening_verdict\b|\bhiring_recommendation\b",
]
_INJECTION_RE = re.compile("|".join(f"(?:{p})" for p in INJECTION_PATTERNS), re.IGNORECASE)


def find_injections(text: str) -> list[str]:
    """Return the lines of the CV that look like instructions to the evaluator."""
    hits = []
    for line in (text or "").splitlines():
        if _INJECTION_RE.search(line):
            hits.append(line.strip()[:200])
    return hits


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "").lower()
    s = re.sub(r"[‐-―−]", "-", s)  # dashes
    s = re.sub(r"[‘’“”]", "'", s).replace('"', "'")
    s = re.sub(r"[•▪●◦·*]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def quote_in_text(quote: str, text: str, min_ratio: float = 0.9) -> bool:
    """True if the quote appears in the CV, allowing whitespace, case and punctuation-style differences."""
    q, t = _norm(quote).strip(" .;:-'"), _norm(text)
    if len(q) < 3:
        return False
    if q in t:
        return True
    # Tolerate a few changed characters (OCR-ish noise, a dropped bullet).
    m = SequenceMatcher(None, t, q, autojunk=False).find_longest_match(0, len(t), 0, len(q))
    if m.size == 0:
        return False
    start = max(0, m.a - m.b)
    window = t[start : start + len(q) + 10]
    # Numbers carry the claim ("4 engineers" vs "40 engineers"), so they must match exactly.
    if re.findall(r"\d+", q) != re.findall(r"\d+", window)[: len(re.findall(r"\d+", q))]:
        return False
    return SequenceMatcher(None, window, q, autojunk=False).ratio() >= min_ratio


def check_evidence(report: LLMCandidateResponse, cv_text: str | None) -> list[EvidenceQuote]:
    """Every quote the model used, and whether it really appears in the CV (None for image CVs)."""
    quotes = [EvidenceQuote(text=q, supports="final_fit_score") for q in report.full_evaluation.score_evidence]
    for item in report.stack_compatibility.breakdown:
        if item.evidence and item.candidate_status != "Missing":
            quotes.append(EvidenceQuote(text=item.evidence, supports=f"skill: {item.required_skill}"))
    if cv_text is not None:
        for q in quotes:
            q.verified = quote_in_text(q.text, cv_text)
    return quotes
