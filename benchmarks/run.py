import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from statistics import mean

from src.config import PROVIDERS, Config
from src.execution import run_tests
from src.langgraph_workflow import LangGraphCodeAssistant
from src.models import Request
from src.storage import Store

from .cases import CASES, held_out

VARIANTS = {
    "single": (1, False, False),
    "retrieval": (1, True, False),
    "retry": (3, True, False),
    "reflection": (3, True, True),
}


def main():
    parser = argparse.ArgumentParser(
        description="Compare generation strategies using hidden contracts."
    )
    parser.add_argument("--limit", type=int, choices=range(1, len(CASES) + 1))
    parser.add_argument("--provider", choices=PROVIDERS)
    parser.add_argument("--variants", nargs="+", choices=VARIANTS, default=list(VARIANTS))
    parser.add_argument("--output", type=Path, default=Path("reports/benchmark.json"))
    args = parser.parse_args()
    cfg = Config()
    if args.provider:
        cfg.provider = args.provider
    demo = cfg.provider == "demo"
    if not cfg.execution_enabled:
        parser.error("Benchmarking requires the Docker runner.")
    if demo and args.limit and args.limit > 3:
        parser.error("Demo supports the first three cases only.")
    cases = CASES[: args.limit or (3 if demo else len(CASES))]
    store = Store(cfg.database_url)
    try:
        results = evaluate(cfg, store, cases, args.variants)
    finally:
        store.engine.dispose()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, indent=2), encoding="utf-8")


def evaluate(cfg, store, cases, variants):
    assistant = LangGraphCodeAssistant(cfg, store)
    results = {
        "model": cfg.model,
        "provider": cfg.provider,
        "started_at": datetime.now(UTC).isoformat(),
        "semantic_search": cfg.semantic_search,
        "scripted": cfg.provider == "demo",
        "strategies": {},
    }
    for variant in variants:
        attempts, retrieve, reflect = VARIANTS[variant]
        rows = []
        for question, name, expression in cases:
            run = assistant.run(
                Request(
                    question=question, max_iterations=attempts, retrieve=retrieve, reflect=reflect
                ),
                persist=False,
            )
            if run.status in ("unverified", "error"):
                raise SystemExit(f"Benchmark incomplete: {run.message}")
            # The workflow never receives this suite or the results of its execution.
            check = run_tests(
                run.attempts[-1].code, held_out(name, expression), cfg.exec_timeout_seconds
            )
            if check.outcome == "unavailable":
                raise SystemExit(check.output)
            rows.append(
                dict(
                    task=name,
                    held_out=check.outcome,
                    internal=run.status,
                    attempts=len(run.attempts),
                    ms=run.elapsed_ms,
                    tokens=run.tokens,
                    calls=run.calls,
                )
            )
        results["strategies"][variant] = dict(
            solved=sum(r["held_out"] == "passed" for r in rows),
            total=len(rows),
            mean_ms=round(mean(r["ms"] for r in rows)),
            cases=rows,
        )
        print(variant, results["strategies"][variant]["solved"], "/", len(rows))
    return results


if __name__ == "__main__":
    main()
