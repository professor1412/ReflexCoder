import json

import pytest

from src.examples import EXAMPLES
from src.models import Check, Request

EXAMPLE = EXAMPLES["Factorial"]


def request(**kwargs):
    return Request(question=EXAMPLE.question, **kwargs)


def test_reflection_and_repair(assistant):
    seen = []
    execute = assistant.executor

    def capture(code, tests, seconds):
        seen.append(tests)
        return execute(code, tests, seconds)

    assistant.executor = capture
    stages = []
    result = assistant.run(request(reflect=True), stages.append)
    assert seen == [EXAMPLE.tests] * 2
    assert result.status == "passed"
    assert stages == [
        "retrieve",
        "prepare_tests",
        "generate",
        "check",
        "reflect",
        "generate",
        "check",
    ]
    assert result.attempts[0].reflection == EXAMPLE.diagnosis
    assert assistant.store.get(result.id) == result
    assert assistant.store.metrics()["repaired"] == 1


def test_no_reflection_or_retrieval(assistant):
    record = assistant.run(request(retrieve=False, tests=EXAMPLE.tests))
    assert not record.sources
    assert "reflect" not in record.stages
    assert record.status == "passed"


def test_retry_limit(assistant):
    record = assistant.run(request(max_iterations=1))
    assert record.status == "failed"
    assert len(record.attempts) == 1
    assert "25" in record.message


def test_repeated_output_stops_early(assistant):
    assistant.executor = lambda *_: Check(outcome="failed", output="wrong")
    result = assistant.run(request(max_iterations=5))
    assert result.status == "failed"
    assert len(result.attempts) == 3
    assert "Repeated" in result.message


def test_pass_on_original_debug(assistant):
    assistant.executor = lambda *_: Check(outcome="passed", output="ok")
    result = assistant.run(request(mode="debug", code=EXAMPLE.original))
    assert result.status == "passed"
    assert len(result.attempts) == 1
    assert "generate" not in result.stages


@pytest.mark.parametrize(
    ("mode", "status"),
    [("tests", "tests_generated"), ("review", "reviewed"), ("debug", "unverified")],
)
def test_nonexecuting_modes(assistant, mode, status):
    assistant.executor = lambda *_: pytest.fail("No code may run")
    record = assistant.run(request(mode=mode, code=EXAMPLE.original, execute=False))
    assert record.status == status


def test_no_docker_does_not_look_like_a_pass(assistant):
    assistant.executor = lambda *_: Check(outcome="unavailable", output="no Docker")
    result = assistant.run(request())
    assert result.status == "unverified"
    assert result.message == "no Docker"
    assert len(result.attempts) == 1


def test_invalid_test_suite(assistant):
    record = assistant.run(request(tests="assert True"))
    assert record.status == "error"
    assert not record.attempts


def test_demo_rejects_arbitrary_prompt(assistant):
    result = assistant.run(Request(question="invent a new function"))
    assert result.status == "error"


def test_huggingface_token_is_lazy(assistant):
    assistant.config.provider = "huggingface"
    result = assistant.run(request())
    assert result.status == "error" and "TOKEN" in result.message


def test_structured_output_recovery(assistant, monkeypatch):
    assistant.config.provider = "ollama"
    replies = iter(["no json", json.dumps({"prefix": "ok", "code": EXAMPLE.fixed, "imports": ""})])
    monkeypatch.setattr(assistant.generator, "_chat", lambda *_: (next(replies), 12))
    record = assistant.run(request(tests=EXAMPLE.tests))
    assert record.calls == 2 and record.tokens == 24
    assert record.status == "passed"


def test_bad_model_response_is_bounded(assistant, monkeypatch):
    assistant.config.provider = "ollama"
    monkeypatch.setattr(assistant.generator, "_chat", lambda *_: ("bad output", 5))
    result = assistant.run(request())
    assert result.status == "error" and result.calls == 2


def test_no_duplicate_generation_after_exception(assistant, monkeypatch):
    assistant.config.provider = "ollama"

    def broken(messages, schema):
        raise RuntimeError("secret")

    monkeypatch.setattr(assistant.generator, "_chat", broken)
    record = assistant.run(request())
    assert record.status == "error" and record.calls == 1
    assert "secret" not in record.message


def test_failed_syntax_routes_to_repair(assistant):
    record = assistant.run(request(mode="debug", code="if!", tests=EXAMPLE.tests, max_iterations=1))
    assert record.status == "failed" and "syntax" in record.message
