from streamlit.testing.v1 import AppTest


def test_streamlit_app_renders_from_repo_root_without_secrets():
    at = AppTest.from_file("src/streamlit-app/app.py", default_timeout=60).run()
    assert not at.exception, [e.message for e in at.exception]
