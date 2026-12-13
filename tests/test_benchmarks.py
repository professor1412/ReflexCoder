from types import SimpleNamespace

import pytest

from benchmarks import run
from benchmarks.cases import CASES, held_out
from src.execution import validate_suite
from src.models import Check


def test_contracts_have_distinct_modules():
    assert len({name for _, name, _ in CASES}) == len(CASES) == 20
    for _, name, expression in CASES:
        validate_suite(held_out(name, expression))


def test_hidden_checks_are_only_evaluated_after_generation(cfg, store, monkeypatch):
    class Assistant:
        def __init__(self, *args):
            pass

        def run(self, request, persist):
            assert request.tests == "" and not persist
            assert "5040" not in request.question
            return SimpleNamespace(
                status="passed",
                attempts=[SimpleNamespace(code="bad draft")],
                calls=2,
                tokens=20,
                elapsed_ms=50,
            )

    def check(code, tests, seconds):
        assert code == "bad draft" and "5040" in tests
        return Check(outcome="failed", output="wrong")

    monkeypatch.setattr(run, "LangGraphCodeAssistant", Assistant)
    monkeypatch.setattr(run, "run_tests", check)
    results = run.evaluate(cfg, store, CASES[:1], ["single"])
    assert results["strategies"]["single"]["solved"] == 0
    assert results["strategies"]["single"]["cases"][0]["internal"] == "passed"


def test_disabled_runner_prevents_benchmark(cfg, monkeypatch):
    monkeypatch.setenv("EXECUTION_ENABLED", "false")
    monkeypatch.setattr("sys.argv", ["benchmarks.run"])
    with pytest.raises(SystemExit) as exc:
        run.main()
    assert exc.value.code == 2
