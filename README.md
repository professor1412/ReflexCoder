# ReflexCoder

**Test-driven Python code generation and repair with LangGraph, FastAPI and Docker.**

[Watch the 48-second demo](docs/demo/reflexcoder.mp4) · [Run locally](#quick-start) · [Architecture](#architecture) · [Evaluation](#evaluation) · [API and configuration](docs/guide.md)

## Problem statement

An AI assistant can write a function that works on the example in the prompt and still fails on the first edge case. If the assistant rewrites its own tests each time it tries a fix, even a green test report can be hard to trust.

ReflexCoder **keeps the tests fixed across attempts**. It runs each candidate in a disposable Docker container, gives the model the failure report, and shows exactly what changed. A separate benchmark checks the final answer against assertions the model never saw.

| Local verification | Code coverage | Evaluation dataset | Model providers |
| :--- | :--- | :--- | :--- |
| [65 tests passed](#verification) | 87% of `src/` statements | [20 Python tasks](benchmarks/cases.py) | Gemini · Ollama · Hugging Face |

## Demo

**What happens when `average([])` should return `None`?** The first implementation divides by zero. The second adds a guard and passes the same two pytest tests, including the checks for fractional results and zero.

[![Animated preview of the Average task, its fixed tests, the failure and the one-line repair. Open the full video.](docs/demo/preview.gif)](docs/demo/reflexcoder.mp4)

[**Full recording · MP4 · 48 seconds**](docs/demo/reflexcoder.mp4) · [Failing traceback](docs/demo/failure.png) · [Code diff](docs/demo/changes.png) · [Test suite](docs/demo/tests.png)

The recording uses **Demo** mode. The drafts and diagnoses are scripted so anyone can reproduce the walkthrough without credentials. Docker runs the tests on both attempts. For a run with a real model, see [the evaluation example](#evaluation).

## Quick start

Use Python 3.13, [uv](https://docs.astral.sh/uv/) and Docker with Linux containers. No model key is required for the demo.

```sh
git clone https://github.com/professor1412/ReflexCoder.git
cd ReflexCoder
uv sync --frozen
docker build -t reflexcoder-runner:1 runner
uv run --frozen python -m src
```

Open [the workbench](http://127.0.0.1:8501) and choose **Demo → Debug → Average**. Leave Docker execution and diagnosis enabled, then click **Debug**. Open **Attempts** to see the traceback and **Changes** to inspect the fix. The [interactive API docs](http://127.0.0.1:8000/docs) run alongside the UI.

To reproduce the repair from a terminal, run the following from the project root.

```sh
uv run --frozen python -m src.main --provider demo --example Average --mode debug --reflect --verbose
```

For custom tasks, [configure a provider](docs/guide.md#models) in the ignored `.env` file using [the template](.env.example). Choose Ollama for local inference, or explicitly select Google Gemini or Hugging Face for hosted inference. Hosted providers receive the task data and may charge for usage.

## Architecture

The Streamlit client submits jobs to FastAPI and polls for completed stages. The CLI calls the same LangGraph workflow directly. Model calls happen outside the execution container.

```mermaid
flowchart TD
    UI[Streamlit workbench] -->|Submit and poll| API[FastAPI job queue]
    API --> G[LangGraph workflow]
    CLI[Python CLI] --> G
    G -->|Optional lookup| R[BM25 or hybrid retrieval]
    R -->|Ranked excerpts| G
    G <-->|Structured output| M[Gemini / Ollama / Hugging Face]
    G -->|Candidate and fixed tests| V[AST checks and Ruff diagnostics]
    V -->|Valid syntax and execution enabled| D[Disposable Docker container]
    D -->|pytest result and traceback| G
    G -->|Completed report| S[(SQLite or PostgreSQL)]
    R -.->|Optional vector search| P[(pgvector)]
    classDef core fill:#0b6656,stroke:#0b6656,color:#ffffff
    classDef runtime fill:#e6f4f0,stroke:#19735e,color:#17352d
    class G core
    class V,D runtime
```

### How the repair loop works

1. **Prepare the task.** Retrieve relevant reference notes and optional Python snippets. Use the caller's pytest suite or generate one from the requirement.
2. **Establish a baseline.** Debug mode tests the original code first. Generate mode starts with a model draft. Review and Write tests return without executing a candidate.
3. **Run the checks.** Parse the source, collect Ruff diagnostics and run pytest in a new container. If Docker is unavailable or execution is disabled, the report says `unverified`.
4. **Repair with evidence.** Send the failing code, diagnostic output and optional diagnosis back to the model. Keep the suite unchanged. Stop on success, a repeated candidate or the configured attempt limit.
5. **Inspect the result.** Save the code, attempts, test output, retrieved sources, latency and available token counts. Export the report or continue debugging from a saved solution.

| Engineering decision | Why it matters | Implementation |
| --- | --- | --- |
| Separate orchestration from inference | The same workflow supports three providers and deterministic test fixtures. | [Graph](src/langgraph_workflow.py) · [Provider adapters](src/code_generator.py) |
| Run pytest outside the application | Each run gets a fresh, non-root environment with CPU, memory, process and time limits. | [Execution policy](src/execution.py) · [Runner](runner/runner.py) |
| Start with keyword search | BM25 works offline. Optional BGE embeddings and pgvector add semantic matches through reciprocal rank fusion. | [Retrieval](src/document_loader.py) · [Storage](src/storage.py) |
| Bound concurrent work | Two workers handle up to four outstanding jobs. The API rejects excess submissions and persists completed reports. | [FastAPI](src/api.py) · [Request and report schemas](src/models.py) |

## Screenshots

Select a screenshot to open it at full resolution.

| Debug a function | Inspect both attempts |
| :---: | :---: |
| [![Average task with the original Python function and retry settings](docs/demo/workspace.png)](docs/demo/workspace.png) | [![Docker pytest traceback followed by a passing second attempt](docs/demo/failure.png)](docs/demo/failure.png) |
| **Review the one-line fix** | **Compare benchmark strategies** |
| [![Unified diff showing the empty-list guard](docs/demo/changes.png)](docs/demo/changes.png) | [![Benchmark dashboard with separate visible and held-out results for the scripted examples](docs/demo/evaluation.png)](docs/demo/evaluation.png) |

[Average solution](docs/demo/solution.png) · [Factorial example](docs/demo-report.png)

## Evaluation

**How often does a repair pass a check the model never saw?** The [benchmark harness](benchmarks/run.py) runs each strategy on the same tasks, then tests the final candidate against a separate, manually written assertion. The repair loop never receives that assertion or its result.

| Strategy | Retrieved context | Attempt limit | Explicit diagnosis |
| --- | :---: | :---: | :---: |
| Single draft | No | 1 | No |
| Retrieval | Yes | 1 | No |
| Retry | Yes | 3 | No |
| Reflection | Yes | 3 | Yes |

In [one recorded Ollama run](docs/evaluation/ollama-smoke.json), Qwen2.5-Coder 1.5B failed its visible suite after two attempts, yet passed the held-out check for `factorial(7)` and `factorial(0)`. That check leaves negative inputs untested. The disagreement shows why the report keeps both outcomes and why a single result cannot establish model accuracy.

Run the three scripted examples to populate **Benchmark results** in the sidebar. Switch to a configured provider to evaluate real generations.

```sh
uv run --frozen python -m benchmarks.run --provider demo
uv run --frozen python -m benchmarks.run --provider ollama --variants single retry --limit 3
```

The [20-task dataset](benchmarks/cases.py) covers arithmetic, strings, collections, search and boundary cases. The report includes per-task outcomes, attempts, model calls, token usage when available and workflow latency. [Benchmark options and report format](docs/guide.md#benchmark)

## Verification

A local Python 3.13 run with Docker and PostgreSQL enabled passed **65 tests** with **87% statement coverage** across `src/`. Ruff formatting, linting and mypy also passed. These results measure the application. The benchmark measures generated code.

```sh
uv run --frozen ruff check .
uv run --frozen ruff format --check .
uv run --frozen mypy src
uv run --frozen pytest -q --cov=src
```

The default test command skips Docker and PostgreSQL integrations unless configured. [Reproduce the full run](docs/guide.md#full-integration-run) or inspect [GitHub Actions](.github/workflows/ci.yml). Tests cover [retry behavior](tests/test_langgraph_workflow.py), [container timeouts](tests/test_code_generator_exec.py), [API jobs](tests/test_api.py), [the Streamlit UI](tests/test_app.py) and [separation of held-out checks](tests/test_benchmarks.py).

## Scope and limitations

- ReflexCoder targets **one Python module per task**. Attached files supply read-only context. The runner has a fixed [dependency set](runner/Dockerfile).
- The app is designed for a **single local user**. The job queue is in memory. Restarting the API loses pending work but keeps saved reports.
- The container has no network or host mounts. Docker shares a kernel, and candidate code runs alongside pytest. This setup is unsuitable for a public service accepting hostile code.
- Saved reports can contain source code, attachments and prompts. Review them before sharing. Keep keys in local configuration and leave tracing off for sensitive work.

[Setup and troubleshooting](docs/guide.md) · [REST API](docs/guide.md#api) · [CLI](docs/guide.md#cli) · [PostgreSQL and pgvector](docs/guide.md#retrieval-and-storage) · [Safety and privacy](docs/guide.md#safety)

## Background

ReflexCoder builds on the execution-feedback pattern in [LangChain's code generation example](https://www.langchain.com/blog/code-execution-with-langgraph). This project adds fixed pytest suites, isolated execution, independent evaluation, retrieval over local sources and a persistent run history.
