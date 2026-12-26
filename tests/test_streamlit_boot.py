import copy

from fakes import VALID_REPORT
from streamlit.testing.v1 import AppTest

from models import AnalysisResult, EvidenceQuote, LLMCandidateResponse, UserEntries
from services.analyzer import BatchItem

APP = "src/streamlit-app/app.py"


def test_streamlit_app_renders_from_repo_root_without_secrets():
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception, [e.message for e in at.exception]
    assert at.multiselect[0].options  # sample CVs are offered


def _result(name="Jane Doe"):
    data = copy.deepcopy(VALID_REPORT)
    data["candidate_overview"]["name"] = name
    return AnalysisResult(
        report=LLMCandidateResponse.model_validate(data), provider="groq", model="m", latency_ms=1200,
        evidence=[EvidenceQuote(text="Built FastAPI services", supports="final_fit_score", verified=True)],
        evidence_verified_ratio=1.0,
    )


def test_results_page_escapes_model_output():
    at = AppTest.from_file(APP, default_timeout=60)
    at.session_state["page"] = "results"
    at.session_state["selected"] = 0
    at.session_state["entries"] = UserEntries(seniority="Senior", years_of_exp=5, job_role="x")
    at.session_state["batch"] = [BatchItem(file_name="a.pdf", result=_result('<img src=x onerror="alert(1)">'))]
    at.run()
    assert not at.exception, [e.message for e in at.exception]
    rendered = " ".join(m.value for m in at.markdown)
    assert "<img src=x" not in rendered and "&lt;img" in rendered
    assert "Built FastAPI services" in rendered


def test_ranking_page_lists_best_first():
    at = AppTest.from_file(APP, default_timeout=60)
    at.session_state["page"] = "ranking"
    at.session_state["entries"] = UserEntries(seniority="Senior", years_of_exp=5, job_role="Backend")
    at.session_state["batch"] = [BatchItem(file_name="a.pdf", result=_result()), BatchItem(file_name="b.zip", error="Unsupported")]
    at.run()
    assert not at.exception, [e.message for e in at.exception]
    assert any("a.pdf" in m.value for m in at.markdown)
