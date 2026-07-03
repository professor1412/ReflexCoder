# LangGraph Code Assistant

A self-correcting coding assistant for LangChain Expression Language (LCEL).
It scrapes LCEL documentation, asks a HuggingFace-hosted model (Qwen 2.5 by
default) to write a structured code solution, actually **executes** the
result in an isolated process, and loops back with the error message when it
fails -- up to a configurable number of attempts. Available as a CLI and as
a Streamlit app.

## How it works

```
START -> generate -> check_code -> end            (imports + code both ran cleanly)
                        |    ^
                        v    |
                     reflect (optional) -> generate  (retry with error feedback)
```

- **generate** -- calls the LLM with the LCEL docs as context and the
  conversation so far, and parses the response into a `CodeSolution`
  (`prefix`, `imports`, `code`) via `PydanticOutputParser`.
- **check_code** -- runs `imports` and `imports + code` with `exec()` in a
  separate process (see [Safety notes](#safety-notes)). Any failure is fed
  back into the conversation as a `user` message.
- **reflect** *(optional, off by default)* -- makes one extra LLM call
  asking it to diagnose the failure before retrying, instead of just
  retrying with the raw traceback.
- The loop ends when the code runs cleanly or `max_iterations` is reached.

See [src/langgraph_workflow.py](src/langgraph_workflow.py) for the graph
definition and [src/code_generator.py](src/code_generator.py) for the model
call and sandboxing.

## Setup

Requires Python 3.10+.

```bash
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env
# then edit .env and set HUGGINGFACEHUB_API_TOKEN (get one at
# https://huggingface.co/settings/tokens)
```

## Usage

### CLI

```bash
python -m src.main "How do I build a RAG chain in LCEL?"

# useful flags
python -m src.main "..." \
  --model Qwen/Qwen2.5-7B-Instruct \
  --max-iterations 5 \
  --reflect \
  --verbose
```

Run `python -m src.main --help` for the full list.

### Streamlit app

```bash
streamlit run src/app.py
```

Load the docs and create the assistant from the sidebar, then ask a
question in the main panel. The sidebar also exposes max iterations and the
reflection toggle.

## Configuration

All settings are environment variables (see [.env.example](.env.example)),
loaded by [src/config.py](src/config.py):

| Variable | Default | Purpose |
|---|---|---|
| `HUGGINGFACEHUB_API_TOKEN` | *(required)* | HuggingFace Hub access token |
| `DEFAULT_MODEL` | `Qwen/Qwen2.5-72B-Instruct` | HF repo id used for generation |
| `MAX_ITERATIONS` | `3` | Max generate/check cycles per question |
| `REFLECTION_MODE` | `do_not_reflect` | `reflect` or `do_not_reflect` |
| `MAX_NEW_TOKENS` | `1024` | Token budget per model call |
| `EXEC_TIMEOUT_SECONDS` | `10` | Kill generated code that runs this long |
| `LANGCHAIN_API_KEY` / `LANGCHAIN_TRACING_V2` / `LANGCHAIN_PROJECT` | unset / `false` / `langgraph-code-assistant` | Optional [LangSmith](https://smith.langchain.com) tracing |

## Testing

```bash
pip install -r requirements-dev.txt
pytest
```

Tests are hermetic: `tests/conftest.py` supplies a dummy HF token and never
loads the real `.env`, and `CodeGenerator`/`DocumentLoader` network calls are
either avoided (constructing an `InferenceClient` doesn't itself call the
network) or mocked. No test suite currently drives the Streamlit UI; verify
that manually with `streamlit run src/app.py`.

## Safety notes

- **`check_imports`/`check_execution` run LLM-generated code.** They do so
  in a separate `multiprocessing` process with a timeout
  (`EXEC_TIMEOUT_SECONDS`) so a hang or crash can't take down the assistant,
  but the process is not sandboxed against filesystem/network access. Don't
  point this at an untrusted model or expose it as a multi-tenant service
  without adding real sandboxing (e.g. a container or gVisor).
- Documentation loading (`DocumentLoader`) follows links up to `max_depth`
  (default 2) from the given URL. Keep it pointed at trusted documentation
  sites.

## Known limitations

- `langchain-community`'s `RecursiveUrlLoader` (used for doc loading) is in
  the process of being deprecated upstream in favor of standalone
  integration packages; it still works today but may need migrating later.
- Quality depends heavily on the chosen model and on how well the scraped
  docs cover the question -- the 7B model is faster but noticeably weaker
  than the 72B default on multi-step LCEL questions.

## Project layout

```
src/
  main.py               CLI entry point
  app.py                 Streamlit UI
  config.py               Env-driven settings (singleton `config`)
  document_loader.py      Scrapes/concatenates LCEL docs
  code_generator.py       LLM call, structured parsing, sandboxed exec checks
  langgraph_workflow.py   The generate/check/reflect state graph
  models.py                Pydantic/TypedDict schemas
tests/                     pytest suite (mirrors src/ modules)
```
