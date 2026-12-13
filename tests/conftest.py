import pytest

from src.config import Config
from src.langgraph_workflow import LangGraphCodeAssistant
from src.models import Check
from src.storage import Store


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    for key in Config.model_fields:
        monkeypatch.delenv(key.upper(), raising=False)
    return Config(_env_file=None, database_url=f"sqlite:///{tmp_path / 'runs.sqlite3'}")


@pytest.fixture
def store(cfg):
    db = Store(cfg.database_url)
    yield db
    db.engine.dispose()


@pytest.fixture
def assistant(store, cfg, monkeypatch):
    monkeypatch.setattr("src.langgraph_workflow.lint", lambda source: "linted")

    def execute(code, tests, seconds):
        if "return n * n" in code:
            return Check(outcome="failed", output="assert 25 == 120")
        return Check(outcome="passed", output="5 passed")

    return LangGraphCodeAssistant(cfg, store, executor=execute)
