import pytest

from src.config import Config


def test_missing_token_raises(monkeypatch):
    monkeypatch.setenv("HUGGINGFACEHUB_API_TOKEN", "")
    with pytest.raises(ValueError):
        Config()


def test_defaults(monkeypatch):
    monkeypatch.setenv("HUGGINGFACEHUB_API_TOKEN", "abc123")
    for var in ("MAX_ITERATIONS", "REFLECTION_MODE", "EXEC_TIMEOUT_SECONDS", "MAX_NEW_TOKENS"):
        monkeypatch.delenv(var, raising=False)

    cfg = Config()

    assert cfg.max_iterations == 3
    assert cfg.reflection_mode == "do_not_reflect"
    assert cfg.exec_timeout_seconds == 10
    assert cfg.max_new_tokens == 1024


def test_reads_overrides(monkeypatch):
    monkeypatch.setenv("HUGGINGFACEHUB_API_TOKEN", "abc123")
    monkeypatch.setenv("MAX_ITERATIONS", "7")
    monkeypatch.setenv("REFLECTION_MODE", "reflect")
    monkeypatch.setenv("EXEC_TIMEOUT_SECONDS", "20")
    monkeypatch.setenv("MAX_NEW_TOKENS", "2048")

    cfg = Config()

    assert cfg.max_iterations == 7
    assert cfg.reflection_mode == "reflect"
    assert cfg.exec_timeout_seconds == 20
    assert cfg.max_new_tokens == 2048
