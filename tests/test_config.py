import pytest
from pydantic import ValidationError

from src.config import Config
from src.models import Request


def test_defaults(cfg):
    assert cfg.provider == "demo"
    assert cfg.max_iterations == 3
    assert cfg.exec_timeout_seconds == 10
    assert not cfg.langchain_tracing_v2


def test_overrides(cfg, monkeypatch):
    monkeypatch.setenv("PROVIDER", "ollama")
    monkeypatch.setenv("MAX_ITERATIONS", "4")
    updated = Config(_env_file=None)
    assert updated.model == updated.ollama_model
    assert updated.max_iterations == 4


@pytest.mark.parametrize(
    "kwargs",
    [
        {"max_iterations": 0},
        {"max_iterations": 6},
        {"exec_timeout_seconds": 0},
        {"provider": "missing"},
    ],
)
def test_invalid_settings(cfg, kwargs):
    with pytest.raises(ValidationError):
        Config(_env_file=None, **kwargs)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"max_iterations": -1},
        {"mode": "debug"},
        {"mode": "review"},
        {"files": {"file.txt": "data"}},
        {"files": {"big.py": "a" * 80001}},
    ],
)
def test_invalid_request(kwargs):
    with pytest.raises(ValidationError):
        Request(question="write code", **kwargs)
