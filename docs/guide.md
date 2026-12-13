# Running ReflexCoder

[Project overview](../README.md) · [Models](#models) · [CLI](#cli) · [API](#api) · [Benchmark](#benchmark) · [Tests and CI](#tests-and-ci) · [Troubleshooting](#troubleshooting)

Run commands from the project root. The examples use Python 3.13. After `uv sync --frozen`, run Python through `uv run --frozen python` or activate the environment. If you prefer pip, install `requirements-dev.txt` in a virtual environment and run the Python commands directly.

## Configuration

The demo runs without a `.env` file. To customize settings, copy [the template](../.env.example) to `.env` once, keeping any existing local credentials. Restart the API after a change. Environment variables take priority over values in the file.

| Setting | Default | Purpose |
| --- | --- | --- |
| `PROVIDER` | `demo` | Default for the UI, CLI and benchmark |
| `MAX_ITERATIONS` | 3 | CLI and UI attempt budget, between 1 and 5. API clients can set `max_iterations` per request. |
| `MAX_NEW_TOKENS` | 768 | Per-call output limit, from 256 to 8,192 |
| `EXEC_TIMEOUT_SECONDS` | 10 | Per-container deadline, from 1 to 60 seconds |
| `EXECUTION_ENABLED` | `true` | Disable to run static checks without executing candidates |
| `API_URL` | `http://127.0.0.1:8000` | Local API address used by the launcher and Streamlit |
| `API_KEY` | Empty | Optional shared key for the local API. Separate from model credentials. |
| `DATABASE_URL` | `sqlite:///reflexcoder.sqlite3` | Persistence for reports and the document index |
| `SEMANTIC_SEARCH` | `false` | Enable hybrid retrieval with PostgreSQL and the semantic extra |
| `LANGCHAIN_TRACING_V2` | `false` | Set to `true` with `LANGCHAIN_API_KEY` to send traces to LangSmith. The default project is `reflexcoder`. |

## Models

| Provider | Setup | Scope |
|---|---|---|
| Demo | Default | Three scripted examples for reproducible walkthroughs |
| Ollama | Run `ollama pull qwen2.5-coder:1.5b` and start Ollama. Select **Ollama** in the sidebar. | Custom tasks on a local model |
| Google Gemini | Add `GEMINI_API_KEY` to the server's local `.env`, restart the API and choose **Google Gemini** in the sidebar. The default model is `gemini-3.1-flash-lite`. | Hosted inference, potentially billable |
| Hugging Face | In `.env`, set `PROVIDER=huggingface`, `HUGGINGFACEHUB_API_TOKEN` and a chat model available to your account in `DEFAULT_MODEL`. Restart the API. | Hosted inference, potentially billable |

For Gemini, set `GEMINI_MODEL` to change the model, or `PROVIDER=gemini` to make it the default. The API also accepts `"provider": "gemini"` on individual tasks. The server sends the key in the request header. Keep it in the ignored `.env` file or an environment variable. Never paste it into the task or commit it to Git. Selecting Gemini sends task content, relevant snippets, tests and diagnostics to Google.

To run Ollama in Docker instead of installing it directly, follow the [official CPU container setup](https://docs.ollama.com/docker) or run the commands below once.

```sh
docker run -d --name reflexcoder-local-ollama --cpus=6 --memory=4g -v reflexcoder-models:/root/.ollama -p 127.0.0.1:11434:11434 ollama/ollama:latest
docker exec reflexcoder-local-ollama ollama pull qwen2.5-coder:1.5b
```

Use `docker stop reflexcoder-local-ollama` and `docker start reflexcoder-local-ollama` to manage that container. The model volume persists. Larger models may require more memory. Set `OLLAMA_MODEL`, `OLLAMA_URL` or `PROVIDER=ollama` in `.env` to change defaults. Provider selection is recorded for every run. The API only accepts hosted requests when hosted inference is configured.

## Workbench

- **Generate** produces one Python module named `solution.py`. Supply a pytest suite or let the model propose one. A custom suite should import from `solution` and include assertions.
- **Debug** checks the supplied module first. This counts toward the limit of one to five attempts. Repeated drafts stop the loop early.
- **Review** pairs code review with Ruff diagnostics. **Write tests** proposes a standalone `test_solution.py`.
- Attach up to 12 UTF-8 Python files totaling 80,000 characters for read-only context. The retriever ranks functions and classes for this request. Attached modules are never installed in the runner.
- **History** stores completed runs, attempts and reports in SQLite by default. Continue debugging from a previous result to create a linked run. Deleting a record removes that record only.
- **Recent performance** summarizes the most recent 200 runs across providers. The dashboard includes demos. Use the benchmark for independent measurements.

## CLI

```sh
python -m src.main --example Factorial --reflect --verbose
python -m src.main --example Average --mode debug --json
python -m src.main "Implement a median function" --provider gemini
python -m src.main "Implement gcd(a,b) for signed integers" --provider ollama
python -m src.main "Handle empty inputs" --provider ollama --mode debug --code solution.py --tests test_solution.py --context helper.py
python -m src.main --help
```

Use `--no-run` to suppress execution, `--no-retrieval` to disable retrieval and `--max-iterations` to cap attempts. Failed, unverified and errored runs return a nonzero exit code. Set `EXECUTION_ENABLED=false` to disable execution for all application requests.

## Retrieval and storage

The default SQLite database is `reflexcoder.sqlite3`. The initial corpus includes seven curated reference notes in `src/references/`. Place trusted Markdown notes there with a title on line one, a source URL on line two and the body below. Startup synchronizes content hashes and splits notes into chunks of up to 1,000 characters with 120 characters of overlap. Removed notes are dropped from the index. Keyword search uses BM25 scoring. It works offline.

For hybrid retrieval, set `POSTGRES_PASSWORD` in `.env` to a local URL-safe password, then use the same value in `DATABASE_URL`. Use a dedicated database. The application creates its tables and enables the vector extension on first use.

```dotenv
POSTGRES_PASSWORD=YOUR_PASSWORD
DATABASE_URL=postgresql+psycopg://reflex:YOUR_PASSWORD@127.0.0.1:55432/reflex
SEMANTIC_SEARCH=true
```

```sh
docker compose up -d --wait database
uv sync --frozen --extra semantic
uv run --frozen --extra semantic python -m src
```

FastEmbed downloads BGE-small-en-v1.5 on first use. Embeddings have 384 dimensions. The index combines pgvector cosine search and keyword results using reciprocal rank fusion. Uploaded code is ranked lexically and never enters the shared reference index.

## API

The CLI invokes the workflow directly. Streamlit calls the FastAPI process. It admits up to four outstanding jobs, runs two concurrently and limits submissions to 20 per minute. The in-memory queue and stage progress disappear on restart. Completed reports persist. For a separate API process run `python -m uvicorn src.api:app`.

The following example needs a running Ollama server. Replace `ollama` with `gemini` to use a configured Gemini account. When `API_KEY` is set, also pass `headers={"X-API-Key": ...}` to the HTTP client.

```python
import time
import httpx

base = "http://127.0.0.1:8000/api/v1"
with httpx.Client(base_url=base) as api:
    job = (
        api.post(
            "/debug",
            json={
                "provider": "ollama",
                "question": "Return None from average(values) for an empty list.",
                "code": "def average(values): return sum(values) / len(values)",
                "tests": "from solution import average\ndef test_empty(): assert average([]) is None",
            },
        )
        .raise_for_status()
        .json()
    )
    while True:
        report = api.get(f"/runs/{job['id']}").raise_for_status().json()
        if report["status"] != "running":
            print(report["status"], report["message"])
            break
        time.sleep(1)
```

| Route | Behavior |
|---|---|
| `POST /api/v1/{generate,debug,review,tests}` | Validate and enqueue a request, return HTTP 202 and run ID |
| `GET /api/v1/runs/{id}` | Poll stages or read the complete report |
| `DELETE /api/v1/runs/{id}` | Remove one completed run |
| `GET /api/v1/history` | Last 30 saved tasks |
| `GET /api/v1/metrics` | Recent counts, outcomes, repairs and mean latency |
| `GET /api/v1/settings` | Available providers and execution settings |
| `GET /health` | Service readiness |

Set `API_KEY` to require an `X-API-Key` header on `/api/v1`. The local Streamlit client reads the same value. Keep both services bound to loopback.

## Benchmark

`benchmarks/cases.py` contains 20 short Python tasks with manually authored checks. Each strategy generates its own visible tests. A separate runner evaluates the final solution against the hidden contract after the workflow stops. The model never receives that check or its outcome.

```sh
python -m benchmarks.run --variants single retry --limit 3
```

Open **Benchmark results** in the sidebar to inspect pass rates and per-task differences between visible and held-out tests. Use `--provider ollama`, `--provider gemini` or `--provider huggingface` to evaluate a real model. Running `python -m benchmarks.run` evaluates all applicable tasks with four strategies. Hosted calls can incur charges. Start small.

| Strategy | Retrieval | Attempts | Explicit diagnosis |
|---|---|---|---|
| single | Off | 1 | Off |
| retrieval | On | 1 | Off |
| retry | On | Up to 3 | Off |
| reflection | On | Up to 3 | On |

`reports/benchmark.json` records model, scripted flag, strategy, per-task public and held-out results, calls, token usage when available, and workflow latency excluding the held-out check. Use `--output` for separate experiments. The scripted provider supports three tasks and tests the evaluation harness only. A passing suite cannot establish correctness outside the checked examples.

## Tests and CI

```sh
uv run --frozen ruff check .
uv run --frozen ruff format --check .
uv run --frozen mypy src
uv run --frozen pytest --cov=src
```

Set `RUN_DOCKER_TESTS=1` after building the runner to include container checks. Set `TEST_DATABASE_URL` to a disposable PostgreSQL database with pgvector for the integration test. The test synchronizes the reference index. GitHub Actions runs these checks and a demo benchmark without model credentials.

### Full integration run

With the runner image built, use a fresh disposable PostgreSQL instance for the pgvector test. This PowerShell example starts a container with an ephemeral data directory, checks readiness and stops only the container it created. The database is removed when it stops.

```powershell
$id = docker run --rm -d -p 127.0.0.1:55577:5432 -e POSTGRES_PASSWORD=localtest -e POSTGRES_DB=reflextest pgvector/pgvector:pg17
if ($LASTEXITCODE -ne 0) { throw "Could not start the test database." }
$previousDatabase = $env:TEST_DATABASE_URL
$previousDocker = $env:RUN_DOCKER_TESTS
try {
    for ($i = 0; $i -lt 30; $i++) {
        docker exec $id pg_isready -h 127.0.0.1 -U postgres -d reflextest
        if ($LASTEXITCODE -eq 0) { break }
        Start-Sleep -Seconds 1
    }
    if ($LASTEXITCODE -ne 0) { throw "Database did not become ready." }
    $env:RUN_DOCKER_TESTS = "1"
    $env:TEST_DATABASE_URL = "postgresql+psycopg://postgres:localtest@127.0.0.1:55577/reflextest"
    uv run --frozen pytest -q --cov=src
    if ($LASTEXITCODE -ne 0) { throw "Tests failed." }
} finally {
    $env:TEST_DATABASE_URL = $previousDatabase
    $env:RUN_DOCKER_TESTS = $previousDocker
    docker stop $id
}
```

The integration test uses a deterministic encoder against actual pgvector queries. Model tests use mocked HTTP responses. Coverage measures exercised statements in `src/` and excludes the runner process. To see exactly what CI runs, open [the workflow](../.github/workflows/ci.yml).

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| `unverified` after generating code | Start Docker, rebuild `reflexcoder-runner:1` and check that both the server and task allow execution. |
| The model selector does not include Gemini | Set `GEMINI_API_KEY` on the API server and restart both processes. |
| Ollama is unreachable | Run `ollama list` on the Ollama host, check `OLLAMA_URL` and confirm the configured model is installed. |
| No benchmark table | Run `uv run --frozen python -m benchmarks.run --provider demo` from the project root. The UI reads `reports/benchmark.json`. |
| Ports are already in use | Stop the previous local instance or set `API_URL` and `STREAMLIT_SERVER_PORT` to unused loopback ports before launching. |
| A third-party import fails inside Docker | Check [the runner image](../runner/Dockerfile). Installing a package on the host does not add it to the runner. |

## Safety

This is a single-user local development tool. Each execution uses an ephemeral, non-root Docker container without network access, application credentials or host mounts. It has a read-only root filesystem, a 16 MiB temporary workspace, one CPU, 256 MiB RAM, 32 processes and a deadline. The image provides Python 3.13, pytest, FastAPI, httpx and langchain-core. It cannot install arbitrary project dependencies.

Docker shares a kernel with its host environment. A malicious candidate can also interfere with pytest running under the same user. Keep this workbench off the public internet. Use stronger isolation and independent verification before accepting untrusted workloads. Review code before running it outside the container.

Run records include submitted source, attachments, test outputs and prompts. Hosted models receive task data and selected excerpts. Enabling LangSmith tracing sends workflow state externally, potentially including entire files. Leave credentials and private source out of prompts. Tracing is off by default.
