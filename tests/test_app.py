import httpx
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

from src.api import create_app


def test_streamlit_generate_report_and_retry(assistant, monkeypatch):
    from pydantic import SecretStr

    assistant.config.gemini_api_key = SecretStr("test-key")
    with TestClient(create_app(assistant.config, assistant)) as client:

        def send(method, url, **kwargs):
            kwargs.pop("timeout", None)
            return client.request(method, httpx.URL(url).path, **kwargs)

        monkeypatch.setattr(httpx, "request", send)
        page = AppTest.from_file("../src/app.py", default_timeout=25).run()
        assert not page.exception
        next(b for b in page.button if b.label == "Generate").click().run()
        assert not page.exception
        assert any(m.value == "Passed" for m in page.metric)
        assert len(page.tabs) == 5
        next(b for b in page.button if b.label == "Run again").click().run()
        assert not page.exception
        latest, previous = assistant.store.recent()
        assert latest.request.parent_id == previous.id
        next(b for b in page.button if b.label == "Benchmark results").click().run()
        assert not page.exception
        assert page.title[0].value == "Held-out checks"
        next(b for b in page.button if b.label == "New task").click().run()
        page.selectbox(key="provider").select("ollama").run()
        assert not page.exception
        assert page.text_area(key="question").label == "Requirement"
        page.selectbox(key="provider").select("gemini").run()
        assert not page.exception
        assert any("Google Gemini" in notice.value for notice in page.info)
