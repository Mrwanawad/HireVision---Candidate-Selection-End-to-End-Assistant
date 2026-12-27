"""Blind labelling tool. A reviewer reads each CV against each job and gives a 1-5 fit label.

    streamlit run eval/label_app.py

The app never shows HireVision's score. Labels are written to eval/labels.csv.
Scale (fixed before any scoring was run):
  1 = not a fit, would not interview      2 = weak, probably not
  3 = borderline, maybe                    4 = good, would interview
  5 = strong, fast-track
"""
import csv
import json
import random
from pathlib import Path

import streamlit as st

HERE = Path(__file__).parent
LABELS = HERE / "labels.csv"
MANIFEST = json.loads((HERE / "manifest.json").read_text(encoding="utf-8"))
SCALE = {1: "1 - Not a fit", 2: "2 - Weak", 3: "3 - Borderline", 4: "4 - Good, would interview", 5: "5 - Strong, fast-track"}


def load_labels() -> dict:
    if not LABELS.exists():
        return {}
    with LABELS.open(encoding="utf-8") as f:
        return {r["pair_id"]: r for r in csv.DictReader(f)}


def save_labels(rows: dict) -> None:
    with LABELS.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["pair_id", "cv", "job", "label", "notes"])
        w.writeheader()
        for pid in sorted(rows):
            w.writerow(rows[pid])


def cv_text(cv_id):
    meta = MANIFEST["cvs"][cv_id]
    text = (HERE / "cvs" / f"{cv_id}.txt").read_text(encoding="utf-8")
    return text.replace("{{NAME}}", meta["name"]).replace("{{CITY}}", meta["city"])


st.set_page_config(page_title="HireVision eval labels", layout="wide")
pairs = [(cv, job) for cv in MANIFEST["cvs"] for job in MANIFEST["jobs"]]
random.Random(42).shuffle(pairs)  # same order every time, not grouped by CV
labels = load_labels()
done = sum(1 for cv, job in pairs if labels.get(f"{cv}__{job}", {}).get("label"))
st.progress(done / len(pairs), text=f"{done} of {len(pairs)} pairs labelled")

i = st.number_input("Pair", 1, len(pairs), value=min(done + 1, len(pairs))) - 1
cv, job_id = pairs[i]
pid = f"{cv}__{job_id}"
job = json.loads((HERE / "jobs" / f"{job_id}.json").read_text(encoding="utf-8"))

left, right = st.columns(2)
with left:
    st.subheader("CV")
    st.text(cv_text(cv))
with right:
    e = job["entries"]
    st.subheader(f"{e['job_role']} at {job['company']}")
    st.caption(f"Source: {job['source_url']}")
    st.markdown(f"**Seniority:** {e['seniority']} | **Years:** {e['years_of_exp']}+")
    st.markdown("**Required skills:** " + ", ".join(e["required_skills"]))
    st.write(e["job_description"])

current = labels.get(pid, {})
with st.form(pid):
    label = st.radio("Your fit label", list(SCALE), format_func=SCALE.get, horizontal=True,
                     index=int(current["label"]) - 1 if current.get("label") else None)
    notes = st.text_input("Notes (optional)", value=current.get("notes", ""))
    if st.form_submit_button("Save and next"):
        if label is None:
            st.error("Pick a label first.")
        else:
            labels[pid] = {"pair_id": pid, "cv": cv, "job": job_id, "label": label, "notes": notes}
            save_labels(labels)
            st.rerun()
