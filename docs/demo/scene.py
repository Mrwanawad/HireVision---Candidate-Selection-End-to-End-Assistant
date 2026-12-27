"""Demo GIF scene for the README. Records the live app with synthetic sample CVs.

    python docs/demo/scene.py
    python ~/.claude/skills/demo-gif/scripts/compose.py docs/demo/build --out docs/demo.gif
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.expanduser("~/.claude/skills/demo-gif/scripts"))
from director import Director, run  # noqa: E402

URL = os.environ.get("DEMO_URL", "https://hirevision.streamlit.app/~/+/")


async def scene(d: Director):
    p = d.page
    await d.goto(URL, settle=3)
    await p.get_by_role("button", name="Analyze").wait_for(timeout=180_000)

    await d.caption("Pick the role", step=1)
    await d.click(p.locator('[data-testid="stSelectbox"] div[data-baseweb="select"]').first)
    await d.click(p.get_by_role("option", name="Data Scientist"))
    await d.hold(0.8)

    await d.caption("Add candidate CVs", step=2)
    for name in ("cv3_data_scientist.pdf", "cv1_backend_laravel.pdf"):
        await d.click(p.locator('[data-testid="stMultiSelect"] input').first)
        await d.click(p.get_by_role("option", name=name))
    await p.keyboard.press("Escape")

    await d.caption("Score them on NVIDIA Nemotron", step=3)
    await d.click(p.get_by_role("button", name="Analyze"))
    await d.fast(p.get_by_text("Ranking for").wait_for(timeout=300_000), label="Analyzing 2 CVs")
    await d.hold(0.6)
    await d.focus(p.get_by_text("Ranking for"), zoom=1.3)
    await d.hold(1.6)
    await d.unfocus()

    await d.caption("Every score cites the CV", step=4)
    await d.click(p.get_by_role("button", name="Details").first)
    await p.get_by_text("Evidence from the CV").wait_for(timeout=60_000)
    box = await p.get_by_text("Evidence from the CV").bounding_box()
    await d.scroll(box["y"] - 120)
    await d.hold(0.5)
    await d.arrow(p.get_by_text("of quotes found verbatim").first, "Checked against the CV")
    await d.hold(2.0)
    await d.clear_arrow()


run(scene, out=str(Path(__file__).with_name("build")), title="HireVision",
    subtitle="Score CVs against a job, with the CV lines behind every score",
    url_label="hirevision.streamlit.app")
