"""Result views. Every string that came from the model or the CV is HTML-escaped before rendering."""
from html import escape

import streamlit as st

from models import AnalysisResult

TEXT, TEXT_MUTED = "#1B2A4A", "#4A5E7A"
GREEN_FG, GREEN_BG = "#1a7f4b", "#d4edda"
AMBER_FG, AMBER_BG = "#7a5200", "#fff3cd"
RED_FG, RED_BG = "#a32d2d", "#fde8e8"
BLUE_FG, BLUE_BG = "#0c5fa5", "#d0e8fb"

VERDICT = {"Fast-Track": (GREEN_FG, GREEN_BG), "Standard": (BLUE_FG, BLUE_BG),
           "Borderline": (AMBER_FG, AMBER_BG), "Reject": (RED_FG, RED_BG)}
HIRE = {"Strong Hire": (GREEN_FG, GREEN_BG), "Hire": (GREEN_FG, GREEN_BG),
        "Conditional Hire": (AMBER_FG, AMBER_BG), "No Hire": (RED_FG, RED_BG)}
SKILL = {"Matched": ("✅", GREEN_FG, GREEN_BG), "Partial": ("⚠️", AMBER_FG, AMBER_BG), "Missing": ("❌", RED_FG, RED_BG)}
LEVEL = {"High": (GREEN_FG, GREEN_BG), "Medium": (AMBER_FG, AMBER_BG), "Low": (RED_FG, RED_BG),
         "Strong": (GREEN_FG, GREEN_BG), "Average": (AMBER_FG, AMBER_BG), "Weak": (RED_FG, RED_BG)}


def e(value) -> str:
    return escape(str(value if value is not None else "—"))


def badge(label: str, color: str, bg: str) -> str:
    return (f'<span style="background:{bg};color:{color};padding:4px 14px;border-radius:99px;'
            f'font-size:16px;font-weight:700;">{e(label)}</span>')


def html(markup: str):
    st.markdown(markup, unsafe_allow_html=True)


def section(title: str):
    st.markdown(f"### {title}")
    st.markdown("---")


def bullets(items):
    for item in items:
        st.text(f"• {item}")  # st.text never interprets markup


def kv(key: str, value):
    c1, c2 = st.columns(2)
    c1.markdown(f"<span style='color:{TEXT_MUTED};font-size:17px;'>{e(key)}</span>", unsafe_allow_html=True)
    c2.markdown(f"<span style='color:{TEXT};font-size:17px;font-weight:600;'>{e(value)}</span>", unsafe_allow_html=True)


def back(label: str, page: str):
    if st.button(label):
        st.session_state.page = page
        st.rerun()


# ── Ranking for a batch ──────────────────────────────────────────────────────
def render_ranking():
    back("← New analysis", "main")
    items = st.session_state.batch or []
    st.markdown(f"## Ranking for {e(st.session_state.entries.job_role)}")
    for i, item in enumerate(items):
        c1, c2, c3, c4 = st.columns([3, 1, 2, 1])
        c1.markdown(f"**{e(item.file_name)}**")
        if item.result is None:
            c2.markdown(f"<span style='color:{RED_FG}'>failed</span>", unsafe_allow_html=True)
            c3.caption(item.error)
            continue
        r = item.result.report
        c2.markdown(f"**{r.full_evaluation.final_fit_score}/100**")
        c3.markdown(badge(r.screening_verdict, *VERDICT.get(r.screening_verdict, (TEXT, "#eee"))),
                    unsafe_allow_html=True)
        if c4.button("Details", key=f"d{i}"):
            st.session_state.selected = i
            st.session_state.page = "results"
            st.rerun()
        st.caption(r.one_line_summary)


# ── One candidate ────────────────────────────────────────────────────────────
def render_results_page():
    items = st.session_state.batch or []
    idx = st.session_state.selected
    if idx is None or idx >= len(items) or items[idx].result is None:
        st.error("No analysis result found.")
        back("← Back", "main")
        return
    res: AnalysisResult = items[idx].result
    r = res.report
    back("← Back to ranking" if len(items) > 1 else "← New analysis", "ranking" if len(items) > 1 else "main")

    for w in res.warnings:
        st.warning(w)

    col_name, col_verdict = st.columns([3, 1])
    col_name.markdown(f"<h1 style='color:{TEXT};margin-bottom:6px;'>{e(r.candidate_overview.name or 'Candidate')}</h1>"
                      f"<p style='color:{TEXT_MUTED};font-size:18px;margin-top:0;'>{e(r.one_line_summary)}</p>",
                      unsafe_allow_html=True)
    col_verdict.markdown("<br>" + badge(r.screening_verdict, *VERDICT.get(r.screening_verdict, (TEXT, "#eee"))),
                         unsafe_allow_html=True)

    # Score and the evidence behind it, first: this is what a recruiter needs to trust.
    ev = r.full_evaluation
    hr_color, hr_bg = HIRE.get(ev.hiring_recommendation, (TEXT_MUTED, "#eee"))
    html(f'<div style="background:{hr_bg};border-left:6px solid {hr_color};padding:20px 24px;border-radius:10px;">'
         f'<p style="margin:0 0 6px;font-size:15px;color:{TEXT_MUTED};font-weight:700;">Final fit score</p>'
         f'<p style="margin:0 0 6px;font-size:30px;font-weight:700;color:{hr_color};">{ev.final_fit_score}/100 · '
         f'{e(ev.hiring_recommendation)}</p>'
         f'<p style="margin:0;font-size:17px;color:{TEXT};line-height:1.6;">{e(ev.recommendation_rationale)}</p></div>')

    section("Evidence from the CV")
    if not res.evidence:
        st.warning("The model gave no CV quotes for this score.")
    for q in res.evidence:
        mark = {True: "✅ found in CV", False: "❌ not found in CV", None: "image CV, not checkable"}[q.verified]
        c1, c2 = st.columns([4, 1])
        c1.markdown(f"> {e(q.text)}  \n<span style='color:{TEXT_MUTED};font-size:14px'>supports {e(q.supports)}</span>",
                    unsafe_allow_html=True)
        c2.markdown(mark)
    if res.evidence_verified_ratio is not None:
        st.caption(f"{res.evidence_verified_ratio:.0%} of quotes found verbatim in the CV.")

    if res.injection_flags:
        section("Manipulation attempts")
        st.error("This CV contains text aimed at the evaluator. It was removed or ignored before scoring.")
        bullets(res.injection_flags)

    col_ov, col_sen = st.columns(2)
    with col_ov:
        section("Candidate overview")
        ov = r.candidate_overview
        for k_, v in {"Current title": ov.current_title,
                      "Experience": f"{ov.total_years_experience} yrs" if ov.total_years_experience else None,
                      "Education": ov.education, "Location": ov.location, "CV language": ov.cv_language,
                      "Open to relocation": ov.open_to_relocation, "Work preference": ov.work_preference}.items():
            kv(k_, v)
    with col_sen:
        section("Seniority")
        sa = r.seniority_assessment
        html(f"<span style='color:{TEXT};font-size:18px;font-weight:600;'>Level: {e(sa.level)}</span>&nbsp;&nbsp;"
             + badge(sa.confidence + " confidence", *LEVEL.get(sa.confidence, (TEXT_MUTED, "#eee"))))
        st.info(sa.justification)
        cs = r.communication_signal
        html(badge(cs.communication_signal, *LEVEL.get(cs.communication_signal, (TEXT_MUTED, "#eee")))
             + f"&nbsp;&nbsp;<span style='color:{TEXT};font-size:17px;'>CV quality: <b>{cs.cv_quality_score}/100</b></span>")

    section("Required skills")
    score = r.stack_compatibility.overall_compatibility_score
    st.progress(score / 100, text=f"Skill match {score}/100")
    for item in r.stack_compatibility.breakdown:
        icon, fg, bg = SKILL.get(item.candidate_status, ("•", TEXT_MUTED, "#eee"))
        c1, c2, c3 = st.columns([2, 1, 3])
        c1.markdown(f"**{e(item.required_skill)}**")
        c2.markdown(badge(f"{icon} {item.candidate_status}", fg, bg), unsafe_allow_html=True)
        c3.markdown(f"<span style='color:{TEXT_MUTED};font-size:16px;'>{e(item.evidence)}</span>", unsafe_allow_html=True)

    col_ct, col_comp = st.columns(2)
    with col_ct:
        section("Career trajectory")
        ct = r.career_trajectory
        kv("Trend", ct.trend)
        kv("Average tenure", f"{round(ct.avg_tenure_months)} months" if ct.avg_tenure_months else None)
        kv("Job hopping", "Yes" if ct.job_hopper_flag else "No")
        kv("Industry match", f"{ct.industry_match_score}/100")
        if ct.industries_worked_in:
            kv("Industries", ", ".join(ct.industries_worked_in))
    with col_comp:
        section("Compensation signal")
        comp = r.compensation_signal
        if comp.estimated_min or comp.estimated_max:
            lo = f"{comp.estimated_min:,.0f}" if comp.estimated_min else "?"
            hi = f"{comp.estimated_max:,.0f}" if comp.estimated_max else "?"
            kv("Estimated range", f"{comp.currency} {lo} – {hi}")
        else:
            st.caption("Not enough information in the CV.")
        if comp.likely_above_budget:
            st.warning("Likely above budget.")

    section("Full evaluation")
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Strengths**")
        bullets(ev.strengths)
        st.markdown("**Notable achievements**")
        bullets(ev.notable_achievements or ["None noted."])
    with c2:
        st.markdown("**Gaps**")
        bullets(ev.gaps)
        st.markdown("**Red flags**")
        bullets(ev.red_flags or ["None identified."])

    st.caption(f"{res.provider} · {res.model} · {res.latency_ms / 1000:.1f}s · "
               f"{res.usage.input_tokens + res.usage.output_tokens} tokens"
               + (f" · ${res.usage.cost_usd:.4f}" if res.usage.cost_usd is not None else "")
               + (" · saved" if res.id else " · not stored"))
