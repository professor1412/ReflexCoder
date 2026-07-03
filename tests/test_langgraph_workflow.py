from src.langgraph_workflow import LangGraphCodeAssistant
from src.models import CodeSolution


def _solution(tag):
    return CodeSolution(prefix=f"solution {tag}", imports="import json", code="x = 1")


def _assistant(**overrides):
    assistant = LangGraphCodeAssistant("dummy context")
    for key, value in overrides.items():
        setattr(assistant, key, value)
    return assistant


def test_decide_to_finish_ends_on_no_error():
    assistant = _assistant(max_iterations=3)
    assert assistant._decide_to_finish({"error": "no", "iterations": 1}) == "end"


def test_decide_to_finish_ends_at_max_iterations_even_with_error():
    assistant = _assistant(max_iterations=2)
    assert assistant._decide_to_finish({"error": "yes", "iterations": 2}) == "end"


def test_decide_to_finish_retries_without_reflection_by_default():
    assistant = _assistant(max_iterations=3, reflection_mode="do_not_reflect")
    assert assistant._decide_to_finish({"error": "yes", "iterations": 1}) == "generate"


def test_decide_to_finish_reflects_when_enabled():
    assistant = _assistant(max_iterations=3, reflection_mode="reflect")
    assert assistant._decide_to_finish({"error": "yes", "iterations": 1}) == "reflect"


def test_generate_solution_succeeds_on_first_try(monkeypatch):
    assistant = _assistant()
    monkeypatch.setattr(assistant.code_generator, "generate_code", lambda ctx, msgs: _solution("ok"))
    monkeypatch.setattr(assistant.code_generator, "check_imports", lambda imports: (True, ""))
    monkeypatch.setattr(assistant.code_generator, "check_execution", lambda imports, code: (True, ""))

    result = assistant.generate_solution("How do I build a chain?")

    assert result["error"] == "no"
    assert result["iterations"] == 1
    assert result["generation"].prefix == "solution ok"


def test_generate_solution_retries_then_succeeds(monkeypatch):
    assistant = _assistant(max_iterations=3)
    calls = {"n": 0}

    def fake_generate(ctx, msgs):
        calls["n"] += 1
        return _solution(calls["n"])

    def fake_check_imports(imports):
        passed = calls["n"] > 1
        return (passed, "" if passed else "bad import")

    monkeypatch.setattr(assistant.code_generator, "generate_code", fake_generate)
    monkeypatch.setattr(assistant.code_generator, "check_imports", fake_check_imports)
    monkeypatch.setattr(assistant.code_generator, "check_execution", lambda imports, code: (True, ""))

    result = assistant.generate_solution("How do I build a chain?")

    assert result["error"] == "no"
    assert result["iterations"] == 2
    assert calls["n"] == 2


def test_generate_solution_stops_at_max_iterations(monkeypatch):
    assistant = _assistant(max_iterations=2)

    monkeypatch.setattr(assistant.code_generator, "generate_code", lambda ctx, msgs: _solution("bad"))
    monkeypatch.setattr(assistant.code_generator, "check_imports", lambda imports: (False, "always fails"))
    monkeypatch.setattr(assistant.code_generator, "check_execution", lambda imports, code: (True, ""))

    result = assistant.generate_solution("How do I build a chain?")

    assert result["error"] == "yes"
    assert result["iterations"] == 2


def test_generate_solution_records_reflection_when_enabled(monkeypatch):
    assistant = _assistant(max_iterations=2, reflection_mode="reflect")

    monkeypatch.setattr(assistant.code_generator, "generate_code", lambda ctx, msgs: _solution("bad"))
    monkeypatch.setattr(assistant.code_generator, "check_imports", lambda imports: (False, "always fails"))
    monkeypatch.setattr(assistant.code_generator, "check_execution", lambda imports, code: (True, ""))
    monkeypatch.setattr(assistant.code_generator, "reflect", lambda ctx, msgs: "root cause: missing import")

    result = assistant.generate_solution("How do I build a chain?")

    reflections = [content for _role, content in result["messages"] if "root cause" in content]
    assert reflections, "expected a reflection message to be recorded in the conversation"
