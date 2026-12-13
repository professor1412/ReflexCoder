import os
import subprocess

import pytest

from src.execution import lint, run_tests, validate_suite

SUITE = "from solution import x\n\ndef test_value():\n    assert x == 1"
docker = pytest.mark.skipif(
    os.getenv("RUN_DOCKER_TESTS") != "1", reason="Build runner and set RUN_DOCKER_TESTS=1"
)


def test_lint():
    assert "F821" in lint("thing = unknown_name")


def test_missing_docker(monkeypatch):
    def missing(*args, **kwargs):
        raise FileNotFoundError()

    monkeypatch.setattr(subprocess, "run", missing)
    assert run_tests("x=1", SUITE, 1).outcome == "unavailable"


def test_command_isolation(monkeypatch):
    def run(args, **kwargs):
        assert "--network=none" in args and "--read-only" in args and "--cap-drop=ALL" in args
        assert "-v" not in args and "--mount" not in args and "--privileged" not in args
        assert "x=1" not in args and b"x=1" in kwargs["input"]
        return subprocess.CompletedProcess(args, 0, b"1 passed, 1 skipped", b"")

    monkeypatch.setattr(subprocess, "run", run)
    assert run_tests("x=1", SUITE, 2).outcome == "failed"


@pytest.mark.parametrize("suite", ["assert True", "import solution", "def test(): x=!", ""])
def test_suite_validation(suite):
    with pytest.raises(ValueError):
        validate_suite(suite)


@pytest.mark.docker
@docker
@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("x=1", "passed"),
        ("x=2", "failed"),
        ("import not_installed_here", "failed"),
        ("while True: pass", "timeout"),
        (
            "from langchain_core.runnables import RunnableLambda\nx=RunnableLambda(lambda v:v).invoke(1)",
            "passed",
        ),
    ],
)
def test_real_container(code, expected):
    result = run_tests(code, SUITE, 2 if expected == "timeout" else 10)
    assert result.outcome == expected, result.output
