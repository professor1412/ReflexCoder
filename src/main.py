import argparse
import sys
from pathlib import Path

from .config import PROVIDERS, Config
from .examples import EXAMPLES
from .langgraph_workflow import LangGraphCodeAssistant
from .models import Request
from .storage import Store


def main():
    parser = argparse.ArgumentParser(description="Generate, test or repair a Python module.")
    parser.add_argument("question", nargs="?")
    parser.add_argument(
        "--mode", choices=["generate", "review", "tests", "debug"], default="generate"
    )
    parser.add_argument("--example", choices=list(EXAMPLES))
    parser.add_argument("--code", type=Path)
    parser.add_argument("--tests", type=Path)
    parser.add_argument("--context", type=Path, action="append", default=[])
    parser.add_argument("--provider", choices=PROVIDERS)
    parser.add_argument("--model")
    parser.add_argument("--max-iterations", type=int)
    parser.add_argument("--reflect", action="store_true")
    parser.add_argument("--no-run", action="store_true")
    parser.add_argument("--no-retrieval", action="store_true")
    parser.add_argument("--verbose", "-v", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    config = Config()
    if args.provider:
        config.provider = args.provider
    if args.model:
        if config.provider == "ollama":
            config.ollama_model = args.model
        elif config.provider == "gemini":
            config = Config(provider="gemini", gemini_model=args.model)
        else:
            config.default_model = args.model
    example = EXAMPLES.get(args.example)
    if not example and not args.question:
        if config.provider == "demo":
            example = EXAMPLES["Factorial"]
        else:
            parser.error("Supply a question or an example.")
    try:
        request = Request(
            question=example.question if example else args.question,
            mode=args.mode,
            code=args.code.read_text(encoding="utf-8")
            if args.code
            else (example.original if example and args.mode != "generate" else ""),
            tests=args.tests.read_text(encoding="utf-8") if args.tests else "",
            files={p.name: p.read_text(encoding="utf-8") for p in args.context},
            reflect=args.reflect,
            retrieve=not args.no_retrieval,
            execute=not args.no_run,
            max_iterations=config.max_iterations
            if args.max_iterations is None
            else args.max_iterations,
        )
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    store = Store(config.database_url)
    try:
        service = LangGraphCodeAssistant(config, store)
        run = service.run(
            request, lambda step: print(step, file=sys.stderr) if args.verbose else None
        )
    finally:
        store.engine.dispose()
    if args.json:
        print(run.model_dump_json(indent=2))
    else:
        print(f"{run.model} / {run.status.upper()} / {run.elapsed_ms} ms")
        print(run.message)
        if run.attempts:
            print(run.attempts[-1].explanation)
            print(run.attempts[-1].code)
        if run.tests:
            print(run.tests)
        for i, attempt in enumerate(run.attempts, 1):
            print(f"Attempt {i}: {attempt.check.outcome}")
            if args.verbose or i == len(run.attempts):
                print(attempt.check.output)
        for source in run.sources:
            print(source.title, source.url)
    return 0 if run.status in ("passed", "reviewed", "tests_generated") else 1


if __name__ == "__main__":
    sys.exit(main())
