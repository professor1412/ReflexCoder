from collections.abc import Callable
from datetime import UTC, datetime
from time import monotonic
from typing import TypedDict
from uuid import uuid4

from langgraph.graph import END, START, StateGraph
from langsmith import Client, tracing_context

from .code_generator import CodeGenerator, ProviderError
from .config import Config
from .document_loader import Index
from .execution import lint, run_tests, syntax_error, validate_suite
from .models import Analysis, Attempt, Check, CodeSolution, Request, Run, TestSuite
from .storage import Store


class State(TypedDict):
    run: Run


class LangGraphCodeAssistant:
    def __init__(self, config: Config, store: Store, generator=None, executor=run_tests):
        self.config = config
        self.store = store
        self.index = Index(store, config.semantic_search)
        self.index.sync()
        self.generator = generator or CodeGenerator(config)
        self.executor = executor
        graph = StateGraph(State)
        for node in ("retrieve", "review", "prepare_tests", "generate", "check", "reflect"):
            graph.add_node(node, getattr(self, node))
        graph.add_edge(START, "retrieve")
        graph.add_conditional_edges(
            "retrieve", lambda s: "review" if s["run"].request.mode == "review" else "prepare_tests"
        )
        graph.add_edge("review", END)
        graph.add_conditional_edges(
            "prepare_tests",
            lambda s: (
                END
                if s["run"].request.mode == "tests"
                else ("check" if s["run"].request.mode == "debug" else "generate")
            ),
        )
        graph.add_edge("generate", "check")
        graph.add_conditional_edges("check", self.route)
        graph.add_edge("reflect", "generate")
        self.workflow = graph.compile()

    def proposer(self, run: Run) -> CodeGenerator:
        provider = run.request.provider
        if not provider or provider == self.config.provider:
            return self.generator
        return CodeGenerator(self.config.model_copy(update={"provider": provider}))

    def retrieve(self, state: State):
        run = state["run"]
        req = run.request
        if req.retrieve:
            run.sources = self.index.search(req.question + " " + req.code[:500], req.files)
        return {"run": run}

    def review(self, state: State):
        run = state["run"]
        source = run.request.code
        analysis = self.proposer(run).ask(
            run,
            Analysis,
            "Review correctness, edge cases and readability. Cite specific lines and suggest concrete changes.",
        )
        run.attempts.append(
            Attempt(
                code=source,
                explanation=analysis.explanation,
                lint=lint(source),
                check=Check(outcome="reviewed", output="Static review only."),
            )
        )
        run.status = "reviewed"
        run.message = "Review complete. Code was not executed."
        return {"run": run}

    def prepare_tests(self, state: State):
        run = state["run"]
        run.tests = (
            run.request.tests
            or self.proposer(run)
            .ask(
                run,
                TestSuite,
                "Write 2 to 4 concise pytest cases for the requirement including boundaries. "
                "Import the public API from solution. Include explicit assert statements. "
                "The original code may contain bugs. Do not include implementation code.",
            )
            .tests
        )
        validate_suite(run.tests)
        if run.request.mode == "tests":
            run.status = "tests_generated"
            run.message = "Test suite generated. Review the expected behavior before running."
        return {"run": run}

    def generate(self, state: State):
        run = state["run"]
        proposal = self.proposer(run).ask(
            run,
            CodeSolution,
            "Write the corrected implementation of solution.py. Solve the requirement and fix any failing logic. "
            "Do not import solution or pytest. Do not include tests. Use an empty imports string when no dependencies are needed. "
            "Place only Python function definitions in code. "
            "Explain the approach or fix in prefix.",
        )
        run.attempts.append(
            Attempt(
                code=proposal.source,
                explanation=proposal.prefix,
                check=Check(outcome="unavailable", output="Pending"),
            )
        )
        return {"run": run}

    def check(self, state: State):
        run = state["run"]
        if not run.attempts:
            run.attempts.append(
                Attempt(
                    code=run.request.code,
                    explanation="Original input",
                    check=Check(outcome="unavailable", output="Pending"),
                )
            )
        attempt = run.attempts[-1]
        attempt.lint = lint(attempt.code)
        if error := syntax_error(attempt.code):
            attempt.check = Check(outcome="failed", output=error)
        elif not run.request.execute or not self.config.execution_enabled:
            attempt.check = Check(
                outcome="unavailable", output="Execution disabled. Only static checks ran."
            )
        elif any(a.code.strip() == attempt.code.strip() for a in run.attempts[:-1]):
            attempt.check = Check(
                outcome="failed", output="Repeated a previous solution. Stopped early."
            )
        else:
            attempt.check = self.executor(attempt.code, run.tests, self.config.exec_timeout_seconds)
        if attempt.check.outcome == "passed":
            run.status = "passed"
            run.message = (
                "The submitted tests passed."
                if run.request.tests
                else "Generated tests passed. Check the test expectations."
            )
        elif attempt.check.outcome == "unavailable":
            run.status = "unverified"
            run.message = attempt.check.output
        else:
            run.status = "failed"
            run.message = attempt.check.output[-500:]
        return {"run": run}

    @staticmethod
    def route(state: State):
        run = state["run"]
        if (
            run.status != "failed"
            or len(run.attempts) >= run.request.max_iterations
            or any(a.code.strip() == run.attempts[-1].code.strip() for a in run.attempts[:-1])
        ):
            return END
        return "reflect" if run.request.reflect else "generate"

    def reflect(self, state: State):
        run = state["run"]
        run.attempts[-1].reflection = (
            self.proposer(run)
            .ask(
                run,
                Analysis,
                "Diagnose the last failure in one short paragraph. Explain the specific repair.",
            )
            .explanation
        )
        return {"run": run}

    def run(
        self,
        request: Request,
        progress: Callable[[str], None] | None = None,
        *,
        persist=True,
        run_id=None,
    ):
        start = monotonic()
        record = Run(
            id=run_id or uuid4().hex,
            created_at=datetime.now(UTC).isoformat(),
            request=request,
            model=self.config.model_copy(
                update={"provider": request.provider or self.config.provider}
            ).model,
        )
        cfg = self.config
        try:
            client = None
            if cfg.langchain_tracing_v2 and cfg.langchain_api_key:
                client = Client(api_key=cfg.langchain_api_key.get_secret_value())
            with tracing_context(
                enabled=client is not None, client=client, project_name=cfg.langchain_project
            ):
                for update in self.workflow.stream({"run": record}, stream_mode="updates"):
                    for node, values in update.items():
                        record = values["run"]
                        record.stages.append(node)
                        if progress:
                            progress(node)
        except (ProviderError, ValueError) as exc:
            record.status = "error"
            record.message = str(exc)[:500]
        except Exception as exc:
            record.status = "error"
            record.message = (
                f"Workflow stopped ({type(exc).__name__}). Check the local configuration."
            )
        record.elapsed_ms = round((monotonic() - start) * 1000)
        if persist:
            self.store.save(record)
        return record
