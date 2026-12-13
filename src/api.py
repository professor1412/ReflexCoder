"""Single-user HTTP service. Run one process on loopback."""

from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from secrets import compare_digest
from threading import Lock
from time import monotonic
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi import Request as HTTPRequest
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .config import Config
from .langgraph_workflow import LangGraphCodeAssistant
from .models import Mode, Request, Run
from .storage import Store


def create_app(config: Config | None = None, assistant=None):
    cfg = config or Config()
    pending: dict[str, list[str]] = {}
    failures: deque[str] = deque(maxlen=30)
    admissions: deque[float] = deque()
    lock = Lock()

    @asynccontextmanager
    async def lifespan(app):
        app.state.service = assistant or LangGraphCodeAssistant(cfg, Store(cfg.database_url))
        with ThreadPoolExecutor(max_workers=2) as pool:
            app.state.pool = pool
            yield
        if not assistant:
            app.state.service.store.engine.dispose()

    app = FastAPI(title="ReflexCoder", version="0.2.0", lifespan=lifespan)
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
    )

    @app.middleware("http")
    async def authorize(request: HTTPRequest, call_next):
        if request.url.path.startswith("/api/"):
            if cfg.api_key and not compare_digest(
                request.headers.get("x-api-key", "").encode(),
                cfg.api_key.get_secret_value().encode(),
            ):
                return JSONResponse({"detail": "Invalid API key."}, 401)
            if request.method == "POST":
                if request.headers.get("content-type", "").split(";")[0] != "application/json":
                    return JSONResponse({"detail": "Expected JSON."}, 415)
                length = request.headers.get("content-length", "")
                if not length.isdigit() or int(length) > 750000:
                    return JSONResponse({"detail": "Request exceeds the 750 KB limit."}, 413)
        return await call_next(request)

    @app.get("/health")
    def health():
        return {"status": "ready"}

    @app.get("/api/v1/settings")
    def settings():
        return {
            "model": cfg.model,
            "provider": cfg.provider,
            "models": {
                "demo": "Built-in examples",
                "ollama": cfg.ollama_model,
                **(
                    {"gemini": cfg.gemini_model}
                    if cfg.gemini_api_key or cfg.provider == "gemini"
                    else {}
                ),
                **({"huggingface": cfg.default_model} if cfg.provider == "huggingface" else {}),
            },
            "max_iterations": cfg.max_iterations,
            "semantic": cfg.semantic_search,
            "execution": cfg.execution_enabled,
            "tracing": bool(cfg.langchain_tracing_v2 and cfg.langchain_api_key),
        }

    @app.get("/api/v1/history")
    def history():
        return [
            {
                "id": r.id,
                "question": r.request.question,
                "mode": r.request.mode,
                "status": r.status,
                "created_at": r.created_at,
            }
            for r in app.state.service.store.recent()
        ]

    @app.get("/api/v1/metrics")
    def metrics():
        return app.state.service.store.metrics()

    @app.get("/api/v1/runs/{run_id}", response_model=Run | dict)
    def get_run(run_id: str):
        with lock:
            if run_id in pending:
                return {"status": "running", "stages": pending[run_id].copy(), "id": run_id}
            if run_id in failures:
                raise HTTPException(500, "Unable to save the run. Check the database.")
        record = app.state.service.store.get(run_id)
        if record is None:
            raise HTTPException(404, "Run not found.")
        return record

    @app.delete("/api/v1/runs/{run_id}")
    def delete_run(run_id: str):
        if not app.state.service.store.remove(run_id):
            raise HTTPException(404, "Run not found.")
        return {"deleted": run_id}

    def run_job(run_id, request):
        def progress(node):
            with lock:
                pending[run_id].append(node)

        try:
            app.state.service.run(request, progress, run_id=run_id)
        except Exception:
            with lock:
                failures.append(run_id)
        finally:
            with lock:
                pending.pop(run_id, None)

    @app.post("/api/v1/{mode}", status_code=202)
    def submit(mode: Mode, request: Request):
        if (request.provider or cfg.provider) == "gemini" and not cfg.gemini_api_key:
            raise HTTPException(503, "Set GEMINI_API_KEY on the API server and restart it.")
        if request.provider == "huggingface" and cfg.provider != "huggingface":
            raise HTTPException(403, "External model access has not been enabled.")
        # Route is authoritative even when the optional body mode is omitted.
        if request.mode != mode:
            if (
                "mode" in request.model_fields_set
                or not request.code.strip()
                or (mode == "tests" and request.tests)
            ):
                raise HTTPException(
                    422, "Match the route mode and supply the required Python source."
                )
            request = Request.model_validate({**request.model_dump(), "mode": mode})
        if request.parent_id and not app.state.service.store.get(request.parent_id):
            raise HTTPException(404, "Parent run not found.")
        request = request.model_copy(update={"provider": request.provider or cfg.provider})
        run_id = uuid4().hex
        with lock:
            now = monotonic()
            while admissions and admissions[0] < now - 60:
                admissions.popleft()
            if len(pending) >= 4 or len(admissions) >= 20:
                raise HTTPException(429, "Capacity reached. Try again shortly.")
            admissions.append(now)
            pending[run_id] = []
        app.state.pool.submit(run_job, run_id, request)
        return {"id": run_id, "status": "queued"}

    return app


app = create_app()
