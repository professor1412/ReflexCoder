import difflib
import json
import sys
import time
from pathlib import Path

import httpx
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.config import Config
from src.examples import EXAMPLES
from src.models import Mode, Request, Run

st.set_page_config(
    page_title="ReflexCoder · Python workbench", page_icon=":material/terminal:", layout="wide"
)
st.html("""<style>
.block-container {max-width:1160px;padding-top:3.4rem}
[data-testid="stSidebar"] {background:#eef1f4;border-right:1px solid #d9dfe6}
[data-testid="stVerticalBlockBorderWrapper"] {background:#fff;border-radius:16px}
h1,h2,h3 {letter-spacing:-.035em}
textarea {font-family:ui-monospace,Consolas,monospace!important;font-size:14px!important}
[data-testid="stMetricValue"] {font-size:1.5rem}
.kicker {color:#096854;font-weight:700;font-size:12px;letter-spacing:.13em;margin-bottom:4px}
</style>""")
cfg = Config()
state = st.session_state
headers = {"X-API-Key": cfg.api_key.get_secret_value()} if cfg.api_key else {}
labels: dict[Mode, str] = {
    "generate": "Generate",
    "debug": "Debug",
    "review": "Review",
    "tests": "Write tests",
}
icons = {
    "passed": "🟢",
    "failed": "🔴",
    "error": "🔴",
    "unverified": "🟠",
    "reviewed": "🔵",
    "tests_generated": "🔵",
}


def api(method, path, **kwargs):
    try:
        res = httpx.request(
            method,
            cfg.api_url.rstrip("/") + "/api/v1/" + path,
            headers=headers,
            timeout=15,
            **kwargs,
        )
        res.raise_for_status()
        return res.json()
    except httpx.HTTPStatusError as exc:
        detail = exc.response.json().get("detail", "Request failed")
        st.error(detail if isinstance(detail, str) else detail[0]["msg"])
        st.stop()
    except httpx.HTTPError:
        st.error("Cannot reach the local API. Start it in the project environment.")
        st.code("python -m uvicorn src.api:app", language="bash")
        st.stop()


def submit(req):
    result = api("POST", req.mode, json=req.model_dump())
    state.current = result["id"]
    st.rerun()


def show_record(item):
    run = Run.model_validate(item)
    st.html('<div class="kicker">RUN REPORT</div>')
    st.subheader(run.request.question)
    cols = st.columns(4)
    for col, label, value in zip(
        cols,
        ["Outcome", "Attempts", "Total time", "Tokens"],
        [
            run.status.replace("_", " ").title(),
            len(run.attempts),
            f"{run.elapsed_ms / 1000:.2f} s",
            run.tokens if run.tokens is not None else "—",
        ],
        strict=True,
    ):
        col.metric(label, value)
    st.caption(f"{run.model}   ·   {run.calls} model calls   ·   {run.id[:8]}")
    display = {
        "passed": st.success,
        "error": st.error,
        "failed": st.error,
        "unverified": st.warning,
    }
    display.get(run.status, st.info)(run.message)
    if run.attempts or run.tests:
        solution, tests, attempts, diff, sources = st.tabs(
            ["Solution", "Tests", "Attempts", "Changes", "References"]
        )
        with solution:
            if run.attempts:
                last = run.attempts[-1]
                st.text(last.explanation)
                st.code(last.code, language="python")
                st.download_button("Download solution.py", last.code, "solution.py", "text/plain")
                with st.expander("Ruff diagnostics", expanded=run.status == "reviewed"):
                    st.code(last.lint, language="text")
            else:
                st.info("The generated suite is available in Tests.")
        with tests:
            if run.tests:
                st.caption(
                    "User-provided suite"
                    if run.request.tests
                    else "Suggested suite · verify the assertions"
                )
                st.code(run.tests, language="python")
                st.download_button(
                    "Download test_solution.py", run.tests, "test_solution.py", "text/plain"
                )
            else:
                st.caption("No test suite for this run.")
        with attempts:
            st.caption("  →  ".join(node.replace("_", " ").title() for node in run.stages))
            for n, a in enumerate(run.attempts, 1):
                with st.expander(
                    f"{n:02d}  ·  {a.check.outcome.upper()}  ·  {a.check.duration_ms} ms",
                    expanded=True,
                ):
                    st.code(a.check.output, language="text")
                    if a.reflection:
                        st.text(a.reflection)
                    st.code(a.code, language="python")
        with diff:
            if run.attempts:
                base = run.request.code or run.attempts[0].code
                delta = "\n".join(
                    difflib.unified_diff(
                        base.splitlines(),
                        run.attempts[-1].code.splitlines(),
                        "original.py",
                        "solution.py",
                        lineterm="",
                    )
                )
                st.code(delta or "No source changes.", language="diff")
        with sources:
            if not run.sources:
                st.caption("No matching references.")
            for doc in run.sources:
                with st.expander(doc.title):
                    if doc.url:
                        st.link_button("Open reference", doc.url)
                    st.code(doc.text, language="python" if not doc.url else "text", wrap_lines=True)
    left, mid, right = st.columns(3)
    if left.button("Run again", icon=":material/replay:", width="stretch"):
        submit(run.request.model_copy(update={"parent_id": run.id, "provider": provider}))
    if run.attempts and provider != "demo" and mid.button("Continue debugging", width="stretch"):
        state.draft = {
            "question": run.request.question,
            "source": run.attempts[-1].code,
            "suite": run.tests,
            "mode": "debug",
            "parent": run.id,
        }
        state.current = None
        st.rerun()
    right.download_button(
        "Export report",
        run.model_dump_json(indent=2),
        "report.json",
        "application/json",
        width="stretch",
    )
    with st.expander("Manage saved run"):
        if st.button("Delete this run"):
            api("DELETE", "runs/" + run.id)
            state.current = None
            st.rerun()


def show_benchmark():
    st.html('<div class="kicker">EVALUATION</div>')
    st.title("Held-out checks")
    st.caption(
        "These checks run after the workflow ends. The model never sees their assertions or results."
    )
    path = Path(__file__).resolve().parents[1] / "reports" / "benchmark.json"
    if not path.exists():
        st.info("Run the benchmark in the project directory, then reopen this view.")
        st.code("python -m benchmarks.run --variants single retry --limit 3", language="bash")
        return
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
        rows = []
        details = []
        for name, result in report["strategies"].items():
            rows.append(
                {
                    "Strategy": name.title(),
                    "Solved": result["solved"],
                    "Tasks": result["total"],
                    "Pass rate": round(100 * result["solved"] / result["total"], 1),
                    "Mean time (s)": round(result["mean_ms"] / 1000, 2),
                }
            )
            details.extend(
                {
                    "Strategy": name,
                    "Task": case["task"],
                    "Visible tests": case["internal"],
                    "Held-out check": case["held_out"],
                    "Attempts": case["attempts"],
                    "Model calls": case["calls"],
                    "Tokens": case["tokens"],
                }
                for case in result["cases"]
            )
    except (ValueError, KeyError, TypeError, OSError, ZeroDivisionError):
        st.warning("Incomplete benchmark report. Generate it again before comparing runs.")
        return
    st.subheader(report["model"])
    if report["scripted"]:
        st.warning(
            "Scripted demo results verify the repair workflow. They do not measure model accuracy."
        )
    st.dataframe(
        rows,
        hide_index=True,
        width="stretch",
        column_config={
            "Pass rate": st.column_config.ProgressColumn(
                "Pass rate", min_value=0, max_value=100, format="%.1f%%"
            )
        },
    )
    st.subheader("Task outcomes")
    st.dataframe(details, hide_index=True, width="stretch")
    st.download_button(
        "Download benchmark", json.dumps(report, indent=2), "benchmark.json", "application/json"
    )


with st.sidebar:
    st.markdown("## :material/terminal: ReflexCoder")
    st.caption("PYTHON WORKBENCH")
    if st.button("New task", icon=":material/add:", type="primary", width="stretch"):
        selected = state.get("provider")
        state.clear()
        if selected:
            state.provider = selected
        st.rerun()
    settings = api("GET", "settings")
    st.caption("MODEL")
    available = list(settings["models"])
    provider = st.selectbox(
        "Provider",
        available,
        index=available.index(settings["provider"]),
        format_func=lambda p: {
            "demo": "Demo",
            "ollama": "Ollama · local",
            "gemini": "Google Gemini",
            "huggingface": "Hugging Face",
        }[p],
        key="provider",
        label_visibility="collapsed",
    )
    st.caption(settings["models"][provider])
    st.caption("Hybrid retrieval" if settings["semantic"] else "Keyword retrieval")
    if st.button("Benchmark results", icon=":material/bar_chart:", width="stretch"):
        state.current = "benchmark"
    stats = api("GET", "metrics")
    with st.expander("Recent performance"):
        st.caption("Latest 200 runs · all models, including demos")
        st.metric("Passed / evaluated", f"{stats['passed']} / {stats['evaluated']}")
        st.metric("Repaired", stats["repaired"])
        st.metric("Mean duration", f"{stats['mean_ms'] / 1000:.1f} s")
    st.divider()
    st.caption("RECENT RUNS")
    for past in api("GET", "history"):
        if st.button(
            icons[past["status"]] + " " + past["question"][:30], key=past["id"], width="stretch"
        ):
            state.current = past["id"]
            st.rerun()

if state.get("current") == "benchmark":
    show_benchmark()
    st.stop()
if state.get("current"):
    target = "runs/" + state.current
    item = api("GET", target)
    if item["status"] == "running":
        with st.status("Working on your request…", expanded=True) as progress:
            timeline = st.empty()
            while item["status"] == "running":
                timeline.text(
                    "\n".join("✓ " + step.replace("_", " ").title() for step in item["stages"])
                    or "Queued"
                )
                time.sleep(0.65)
                item = api("GET", target)
            progress.update(label="Run complete", state="complete")
        st.rerun()
    show_record(item)
    st.stop()

if "draft" in state:
    state.update(state.pop("draft"))
demo = provider == "demo"
st.html('<div class="kicker">WORKSPACE &nbsp; / &nbsp; PYTHON 3.13</div>')
st.title("Build and test Python code")
st.caption(
    "Start with a requirement or a failing function. Inspect each attempt and download the result."
)
mode: Mode = (
    st.segmented_control(
        "Task",
        list(labels),
        format_func=labels.__getitem__,
        required=True,
        default="generate",
        selection_mode="single",
        key="mode",
        label_visibility="collapsed",
    )
    or "generate"
)
if demo:
    st.info(
        "Demo mode uses scripted drafts and repairs. Docker runs the actual tests. Choose a model in the sidebar for custom tasks."
    )
    example = EXAMPLES[st.selectbox("Example", list(EXAMPLES))]
    question = example.question
    st.write(question)
    code = example.original if mode != "generate" else ""
    if code:
        st.code(code, language="python")
    suite = ""
    files = {}
else:
    if provider == "gemini":
        st.info(
            "Google Gemini receives your task, selected context, code, tests and failure reports. API usage may incur charges."
        )
    st.caption(
        "Run history includes your code and attachments. Relevant excerpts go to your selected model. Leave out secrets."
    )
    if settings["tracing"]:
        st.warning("External tracing is enabled.")
    question = st.text_area(
        "Requirement",
        placeholder="Implement unique(values) preserving the order of first occurrence.",
        key="question",
    )
    code = st.text_area("Python module", height=210, key="source") if mode != "generate" else ""
    suite = ""
    if mode in ("debug", "generate"):
        suite = st.text_area(
            "Fixed pytest suite (optional)", placeholder="from solution import unique", key="suite"
        )
    with st.expander("Related Python files"):
        uploads = st.file_uploader(
            "Read-only retrieval context", type=["py"], accept_multiple_files=True
        )
        try:
            files = {f.name: f.getvalue().decode("utf-8") for f in uploads}
        except UnicodeError:
            st.error("Attach UTF-8 source files.")
            st.stop()
with st.container(border=True):
    retrieve = st.toggle("Retrieve relevant references", True)
    running = mode in ("debug", "generate")
    if running:
        limit = st.slider(
            "Maximum attempts",
            1,
            5,
            settings["max_iterations"],
            help="Debug mode counts the original as attempt one.",
        )
        reflect = st.checkbox("Diagnose failures before repairing", True)
        execute = st.checkbox(
            "Run tests in Docker", settings["execution"], disabled=not settings["execution"]
        )
    if st.button(labels[mode], type="primary", icon=":material/play_arrow:", width="stretch"):
        try:
            req = Request(
                question=question,
                mode=mode,
                provider=provider,
                code=code,
                tests=suite,
                files=files,
                retrieve=retrieve,
                execute=running and execute,
                reflect=running and reflect,
                max_iterations=limit if running else 1,
                parent_id=state.get("parent"),
            )
        except ValueError as exc:
            st.error(str(exc))
        else:
            submit(req)
