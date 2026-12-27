"""HireVision recruiter UI.  Run from the repo root:  streamlit run src/streamlit-app/app.py"""
import os
import sys

_here = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [_here, os.path.abspath(os.path.join(_here, ".."))]

# Streamlit only reloads files next to this script. When a deploy changes the core under src/,
# drop the stale modules so the running server picks up the new code without a manual reboot.
from pathlib import Path as _P

_src_version = max(f.stat().st_mtime for f in _P(_here).parent.rglob("*.py"))
if getattr(sys, "_hirevision_src_version", None) != _src_version:
    for _name in list(sys.modules):
        if _name.split(".")[0] in {"config", "controllers", "models", "schemas", "services", "stores", "results_page"}:
            del sys.modules[_name]
    sys._hirevision_src_version = _src_version

import asyncio
import json
from pathlib import Path

import streamlit as st

st.set_page_config(page_title="HireVision", layout="wide")

from results_page import render_ranking, render_results_page
from ui.style import apply_styles

from config.config import get_settings
from controllers import CVFile, DataController, FileRejected
from controllers.DataController import EXTENSION_TYPES
from models import UserEntries, parse_skills
from services.analyzer import analyze_many

apply_styles()
settings = get_settings()


def visitor_ip() -> str:
    """Real client IP behind a proxy (Fly, Streamlit Cloud), so one visitor can't use up everyone's limit."""
    h = st.context.headers
    forwarded = h.get("Fly-Client-IP") or (h.get("X-Forwarded-For") or "").split(",")[0].strip()
    return forwarded or st.context.ip_address or "local"

SAMPLES = Path(_here).parent / "assets" / "samples"
SAMPLE_JOBS = json.loads((SAMPLES / "jobs.json").read_text(encoding="utf-8"))
SENIORITY = UserEntries.model_fields["seniority"].examples
BATCH_LIMIT = min(settings.BATCH_MAX_FILES, 5) if settings.DEMO_MODE else settings.BATCH_MAX_FILES

st.session_state.setdefault("page", "main")
st.session_state.setdefault("batch", None)
st.session_state.setdefault("selected", None)

if st.session_state.page == "results":
    render_results_page()
    st.stop()
if st.session_state.page == "ranking":
    render_ranking()
    st.stop()

# ── Header ──────────────────────────────────────────────────────────────────
c1, c2 = st.columns([2, 1])
c1.markdown('<h1 style="font-family:Times New Roman;font-size:clamp(26px,3vw,45px);white-space:nowrap;margin-top:-60px;margin-left:-60px;">'
            "<i>Candidate Selection Assistant</i></h1>", unsafe_allow_html=True)
c2.markdown('<h1 style="font-family:Times New Roman;margin-top:-60px;font-size:clamp(30px,3.6vw,57px);white-space:nowrap;text-align:right">'
            "HireVision</h1>", unsafe_allow_html=True)

provider = settings.LLM_PROVIDER
model = getattr(settings, f"{provider.upper()}_MODEL", "")
PROVIDER_LABELS = {"nvidia": "NVIDIA API Catalog", "groq": "Groq", "mistral": "Mistral AI", "ollama": "Ollama (local)"}
provider_label = PROVIDER_LABELS.get(provider.lower(), provider)
st.markdown(
    '<p style="font-family:Times New Roman;font-size:17px;margin-top:-30px">'
    f"<b>LLM provider:</b> {provider_label} &nbsp;·&nbsp; <b>Model:</b> {model}</p>",
    unsafe_allow_html=True,
)
st.sidebar.markdown(f"**Provider:** {provider_label}  \n**Model:** {model}")
if settings.LLM_FALLBACKS:
    st.sidebar.markdown("**Fallbacks:** " + ", ".join(settings.LLM_FALLBACKS))
if settings.DEMO_MODE:
    st.sidebar.info(
        "Public demo. Uploaded CVs are processed in memory and never stored. "
        f"Up to {BATCH_LIMIT} CVs per run, {settings.RATE_LIMIT_PER_MINUTE} analyses a minute."
    )
import time as _time

st.sidebar.caption(f"Build {_time.strftime('%Y-%m-%d %H:%M', _time.gmtime(_src_version))} UTC")
st.sidebar.markdown("Every score quotes the CV lines behind it, and each quote is checked against the CV.")

# ── Quick try: one click fills the job and attaches a matching synthetic CV ──
QUICK_TRIES = [
    ("Data Scientist", "cv3_data_scientist.pdf", "Data Scientist role + data scientist CV"),
    ("Senior Backend Engineer (Python)", "cv1_backend_laravel.pdf", "Backend role + Laravel developer CV"),
    ("QA Automation Engineer", "cv2_qa_csharp.pdf", "QA Automation role + QA engineer CV"),
]


def load_quick_try(job_name: str, cv_name: str) -> None:
    st.session_state.sample_job = job_name
    st.session_state.picked = [cv_name]
    st.session_state.quick_try = cv_name


st.markdown("**Try it in one click:** each button fills in a real-style job and attaches a synthetic CV.")
for col, (job_name, cv_name, label) in zip(st.columns(len(QUICK_TRIES)), QUICK_TRIES, strict=True):
    col.button(label, key=f"try_{cv_name}", on_click=load_quick_try, args=(job_name, cv_name),
               width="stretch")
if st.session_state.get("quick_try"):
    st.success(f"Sample loaded: {st.session_state.quick_try} is attached and the job is filled in. "
               "Press **Analyze** below.")

# ── Job ─────────────────────────────────────────────────────────────────────
sample_job = st.selectbox("Start from a sample job (optional)", ["—", *SAMPLE_JOBS], key="sample_job")
job = SAMPLE_JOBS.get(sample_job, {})
k = sample_job  # re-key the inputs so picking a sample refills them

e1, e2, e3 = st.columns(3)
seniority = e1.select_slider("Seniority", options=SENIORITY,
                             value=job.get("seniority", "Mid-Level"), key=f"sen{k}")
years_of_exp = e2.slider("Years of experience", 0, 19, value=job.get("years_of_exp", 3), key=f"yrs{k}")
job_role = e3.text_input("Job role", value=job.get("job_role", ""), key=f"role{k}")
e4, e5 = st.columns(2)
skills_text = e4.text_area("Required skills", value=", ".join(job.get("required_skills", [])), key=f"sk{k}",
                           help="Comma or new line separated, e.g. Python, Machine Learning, scikit-learn")
job_description = e5.text_area("Job description", value=job.get("job_description", ""), key=f"jd{k}")

# ── CVs ─────────────────────────────────────────────────────────────────────
uploads = st.file_uploader(f"Candidate CVs (up to {BATCH_LIMIT})", accept_multiple_files=True,
                           type=[ext.lstrip(".") for ext in EXTENSION_TYPES])
samples = sorted(p.name for p in SAMPLES.iterdir() if p.suffix.lower() in EXTENSION_TYPES)
picked = st.multiselect("…or try sample CVs (synthetic)", samples, key="picked")

cvs = [CVFile(u.name, u.type or "", u.getvalue()) for u in uploads or []]
cvs += [CVFile(name, EXTENSION_TYPES[Path(name).suffix.lower()], (SAMPLES / name).read_bytes()) for name in picked]

for cv in cvs:
    try:
        DataController().validate(cv)
    except FileRejected as e:
        st.error(f"{cv.name}: {e}")
        st.stop()

if st.button("Analyze", type="primary"):
    if not cvs:
        st.warning("Upload a CV or pick a sample first.")
        st.stop()
    if len(cvs) > BATCH_LIMIT:
        st.warning(f"Up to {BATCH_LIMIT} CVs per run.")
        st.stop()
    if not job_role.strip():
        st.warning("Add the job role.")
        st.stop()
    entries = UserEntries(seniority=seniority, years_of_exp=years_of_exp, job_role=job_role,
                          required_skills=parse_skills(skills_text), job_description=job_description)
    with st.spinner(f"Analyzing {len(cvs)} CV{'s' if len(cvs) > 1 else ''}…"):
        try:
            items = asyncio.run(analyze_many(cvs, entries, client_key=visitor_ip()))
        except FileRejected as e:
            st.error(str(e))
            st.stop()

    st.session_state.batch = items
    st.session_state.entries = entries
    if len(items) == 1 and items[0].result:
        st.session_state.selected = 0
        st.session_state.page = "results"
    else:
        st.session_state.page = "ranking"
    st.rerun()
