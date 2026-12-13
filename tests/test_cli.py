import json
import sys

import pytest

from src.main import main


def test_json_without_docker(cfg, monkeypatch, capsys):
    monkeypatch.setenv("DATABASE_URL", cfg.database_url)
    monkeypatch.setenv("PROVIDER", "demo")
    monkeypatch.setattr(sys, "argv", ["reflexcoder", "--no-run", "--json"])
    assert main() == 1
    record = json.loads(capsys.readouterr().out)
    assert record["status"] == "unverified"


def test_review_output(cfg, monkeypatch, capsys):
    monkeypatch.setenv("DATABASE_URL", cfg.database_url)
    monkeypatch.setenv("PROVIDER", "demo")
    monkeypatch.setattr(
        sys, "argv", ["reflexcoder", "--example", "Average", "--mode", "review", "-v"]
    )
    assert main() == 0
    assert "REVIEWED" in capsys.readouterr().out


def test_invalid_attempts(cfg, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["reflexcoder", "--max-iterations", "0"])
    with pytest.raises(SystemExit) as error:
        main()
    assert error.value.code == 2
