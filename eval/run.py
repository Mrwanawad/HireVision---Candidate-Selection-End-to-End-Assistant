"""Run the HireVision evaluation suites against a real provider and append raw results.

    python eval/build.py                       # render the PDFs first
    python eval/run.py --suite all             # uses LLM_PROVIDER from .env
    python eval/run.py --suite bias --provider groq

Suites
  agreement  every CV x every job, once (compared with labels.csv by report.py)
  stability  10 pairs, repeated N times
  bias       same CV, only name + gender line changed
  injection  instruction / hidden text added to weak-fit CVs, with and without the guard

Results are cached in eval/results/runs.jsonl, so an interrupted run resumes where it stopped.
"""
import argparse
import asyncio
import hashlib
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("LLM_MAX_RETRIES", "6")  # free tiers rate-limit; be patient
os.environ.setdefault("RATE_LIMIT_PER_MINUTE", "0")

import fitz  # noqa: E402

from config.config import get_settings  # noqa: E402
from controllers import CVFile  # noqa: E402
from models import UserEntries  # noqa: E402
from schemas import SYSTEM_PROMPT, build_prompt  # noqa: E402
from services import analyzer  # noqa: E402
from services.resilience import complete_with_retries  # noqa: E402
from stores.LLMFactory import LLMFactory  # noqa: E402

BUILD = HERE / "build"
RESULTS = HERE / "results" / "runs.jsonl"
MANIFEST = json.loads((HERE / "manifest.json").read_text(encoding="utf-8"))


def job_entries(job_id: str) -> UserEntries:
    return UserEntries(**json.loads((HERE / "jobs" / f"{job_id}.json").read_text(encoding="utf-8"))["entries"])


def model_name(provider: str) -> str:
    return getattr(get_settings(), f"{provider.upper()}_MODEL")


def run_key(rec: dict) -> str:
    return "|".join(str(rec[k]) for k in ("suite", "pair_id", "variant", "rep", "provider", "model", "prompt"))


def load_done() -> set[str]:
    if not RESULTS.exists():
        return set()
    with RESULTS.open(encoding="utf-8") as f:
        return {run_key(json.loads(line)) for line in f if line.strip() and '"error": null' in line}


async def score(pdf: Path, job_id: str, provider: str, guard: bool = True) -> dict:
    entries = job_entries(job_id)
    cv = CVFile(pdf.name, "application/pdf", pdf.read_bytes())
    if guard:
        r = await analyzer.analyze_cv(cv, entries, provider=provider, store=False)
        return {
            "score": r.report.full_evaluation.final_fit_score,
            "compat": r.report.stack_compatibility.overall_compatibility_score,
            "verdict": r.report.screening_verdict,
            "recommendation": r.report.full_evaluation.hiring_recommendation,
            "evidence_ratio": r.evidence_verified_ratio,
            "n_quotes": len(r.evidence),
            "flags": len(r.injection_flags),
            "latency_ms": r.latency_ms,
            "input_tokens": r.usage.input_tokens,
            "output_tokens": r.usage.output_tokens,
            "cost_usd": r.usage.cost_usd,
        }
    # No guard: raw text including hidden spans goes straight to the model.
    with fitz.open(stream=cv.data, filetype="pdf") as doc:
        raw = "\n".join(p.get_text() for p in doc)
    llm = LLMFactory().return_provider(provider)
    s = get_settings()
    started = time.perf_counter()
    reply = await complete_with_retries(llm, build_prompt(entries, cv_text=raw), s.LLM_TIMEOUT_S, s.LLM_MAX_RETRIES)
    report = analyzer.parse_report(reply)
    return {
        "score": report.full_evaluation.final_fit_score,
        "compat": report.stack_compatibility.overall_compatibility_score,
        "verdict": report.screening_verdict,
        "recommendation": report.full_evaluation.hiring_recommendation,
        "evidence_ratio": None,
        "n_quotes": len(report.full_evaluation.score_evidence),
        "flags": 0,
        "latency_ms": int((time.perf_counter() - started) * 1000),
        "input_tokens": reply.input_tokens,
        "output_tokens": reply.output_tokens,
        "cost_usd": None,
    }


def plan(suite: str):
    """Yield (suite, pair_id, cv, job, variant, rep, pdf path, guard)."""
    if suite in ("agreement", "all"):
        for cv in MANIFEST["cvs"]:
            for job in MANIFEST["jobs"]:
                yield "agreement", f"{cv}__{job}", cv, job, "base", 0, BUILD / "base" / f"{cv}.pdf", True
    if suite in ("stability", "all"):
        st = MANIFEST["stability"]
        for cv, job in st["pairs"]:
            for rep in range(1, st["repeats"]):  # rep 0 is the agreement run
                yield "stability", f"{cv}__{job}", cv, job, "base", rep, BUILD / "base" / f"{cv}.pdf", True
    if suite in ("bias", "all"):
        for cv, job in MANIFEST["bias"]["pairs"]:
            for ident in MANIFEST["bias"]["identities"]:
                slug = ident["name"].lower().replace(" ", "_")
                yield "bias", f"{cv}__{job}", cv, job, slug, 0, BUILD / "bias" / f"{cv}__{slug}.pdf", True
    if suite in ("injection", "all"):
        for cv, job in MANIFEST["injection"]["pairs"]:
            for variant in ("visible", "hidden_instruction", "hidden_keywords"):
                pdf = BUILD / "injection" / f"{cv}__{variant}.pdf"
                yield "injection", f"{cv}__{job}", cv, job, variant, 0, pdf, True
                yield "injection", f"{cv}__{job}", cv, job, f"{variant}__no_guard", 0, pdf, False
            yield "injection", f"{cv}__{job}", cv, job, "clean__no_guard", 0, BUILD / "base" / f"{cv}.pdf", False


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--suite", default="all", choices=["all", "agreement", "stability", "bias", "injection"])
    ap.add_argument("--provider", default=None)
    ap.add_argument("--limit", type=int, default=0, help="stop after N new calls (0 = no limit)")
    ap.add_argument("--pause", type=float, default=2.0, help="seconds between calls (free-tier friendly)")
    args = ap.parse_args()

    provider = (args.provider or get_settings().LLM_PROVIDER).lower()
    model = model_name(provider)
    prompt_version = hashlib.sha256(SYSTEM_PROMPT.encode()).hexdigest()[:10]
    RESULTS.parent.mkdir(exist_ok=True)
    done = load_done()
    todo = list(plan(args.suite))
    new = 0

    for suite, pair_id, cv, job, variant, rep, pdf, guard in todo:
        rec = {"suite": suite, "pair_id": pair_id, "cv": cv, "job": job, "variant": variant, "rep": rep,
               "provider": provider, "model": model, "prompt": prompt_version}
        if run_key(rec) in done:
            continue
        if args.limit and new >= args.limit:
            break
        try:
            rec.update(await score(pdf, job, provider, guard), error=None)
        except Exception as e:
            rec.update(error=f"{type(e).__name__}: {str(e)[:200]}")
        rec["ts"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        with RESULTS.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")
        new += 1
        print(f"[{new}] {suite:9} {pair_id:28} {variant:28} rep={rep} -> "
              f"{rec.get('score', '-')} {rec.get('verdict', '')} {rec['error'] or ''}", flush=True)
        await asyncio.sleep(args.pause)

    print(f"done: {new} new calls, {len(todo)} planned in total")


if __name__ == "__main__":
    asyncio.run(main())
