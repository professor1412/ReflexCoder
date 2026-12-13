import json
from types import SimpleNamespace

import httpx
import pytest
from pydantic import SecretStr

from src.examples import EXAMPLES
from src.models import Request


def test_gemini_structured_response(assistant, monkeypatch):
    assistant.config.gemini_api_key = SecretStr("test-gemini-key")

    def post(url, headers, json, timeout):
        assert (
            url
            == "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.1-flash-lite:generateContent"
        )
        assert headers["x-goog-api-key"] == "test-gemini-key"
        assert "test-gemini-key" not in str(json)
        config = json["generationConfig"]
        assert config["responseMimeType"] == "application/json"
        assert "explanation" in config["responseJsonSchema"]["properties"]
        assert "average" in json["contents"][0]["parts"][0]["text"]
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {"thought": True, "text": "ignore"},
                                {"text": '{"explanation":"Check emptiness."}'},
                            ]
                        }
                    }
                ],
                "usageMetadata": {"totalTokenCount": 52},
            },
        )

    monkeypatch.setattr(httpx, "post", post)
    example = EXAMPLES["Average"]
    record = assistant.run(
        Request(question=example.question, mode="review", code=example.original, provider="gemini")
    )
    assert record.tokens == 52 and record.status == "reviewed"
    assert record.attempts[0].explanation == "Check emptiness."
    assert record.model == assistant.config.gemini_model
    assert "test-gemini-key" not in record.model_dump_json()


@pytest.mark.parametrize(
    ("status", "payload", "expected"),
    [
        (429, {"error": {"message": "test-gemini-key"}}, "quota"),
        (403, {}, "restrictions"),
        (200, {"candidates": []}, "no candidates"),
        (200, {"candidates": [{"finishReason": "MAX_TOKENS"}]}, "output limit"),
    ],
)
def test_gemini_errors_are_safe(assistant, monkeypatch, status, payload, expected):
    assistant.config.gemini_api_key = SecretStr("test-gemini-key")
    monkeypatch.setattr(httpx, "post", lambda *a, **kw: httpx.Response(status, json=payload))
    record = assistant.run(Request(question="Write an average function", provider="gemini"))
    assert record.status == "error" and expected in record.message and record.calls == 1
    assert "test-gemini-key" not in record.model_dump_json()


def test_ollama_schema_and_retrieved_context(assistant, monkeypatch):
    example = EXAMPLES["Average"]

    def post(url, json, timeout):
        assert url.endswith("/api/chat")
        assert "explanation" in json["format"]["properties"]
        assert "average" in json["messages"][1]["content"]
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={
                "message": {"content": '{"explanation":"Check empty inputs."}'},
                "prompt_eval_count": 40,
                "eval_count": 10,
            },
        )

    monkeypatch.setattr(httpx, "post", post)
    record = assistant.run(
        Request(question=example.question, mode="review", code=example.original, provider="ollama")
    )
    assert record.tokens == 50 and record.status == "reviewed"
    assert record.model == assistant.config.ollama_model


def test_huggingface_uses_chat_endpoint(assistant, monkeypatch):
    example = EXAMPLES["Average"]
    assistant.config.provider = "huggingface"
    assistant.config.huggingfacehub_api_token = SecretStr("fake")

    class Fake:
        def __init__(self, api_key, timeout):
            assert api_key == "fake"

        def chat_completion(self, **kwargs):
            assert kwargs["model"] == assistant.config.default_model
            content = json.dumps({"tests": example.tests})
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content=content))], usage=None
            )

    monkeypatch.setattr("src.code_generator.InferenceClient", Fake)
    record = assistant.run(Request(question=example.question, mode="tests", code=example.original))
    assert record.tests == example.tests and record.status == "tests_generated"
