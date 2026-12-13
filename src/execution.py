"""Never import a candidate on the server. Only the disposable container runs pytest."""

import ast
import json
import re
import subprocess
import sys
from contextlib import suppress
from time import monotonic
from uuid import uuid4

from .models import Check, Outcome

IMAGE = "reflexcoder-runner:1"


def syntax_error(source: str) -> str:
    try:
        ast.parse(source)
        return ""
    except (SyntaxError, ValueError, RecursionError) as exc:
        return str(exc)


def validate_suite(tests: str) -> None:
    if problem := syntax_error(tests):
        raise ValueError(f"Test syntax error: {problem}")
    nodes = list(ast.walk(ast.parse(tests)))
    imports = any(
        isinstance(n, ast.ImportFrom)
        and n.module == "solution"
        or isinstance(n, ast.Import)
        and any(a.name == "solution" for a in n.names)
        for n in nodes
    )
    if not imports or not any(isinstance(n, ast.Assert) for n in nodes):
        raise ValueError("Tests must import solution and contain at least one assert.")


def lint(source: str) -> str:
    try:
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "ruff",
                "check",
                "--isolated",
                "--no-cache",
                "--output-format=concise",
                "--select=E,F,B,UP",
                "-",
            ],
            input=source.encode(),
            capture_output=True,
            timeout=5,
        )
        return (result.stdout or result.stderr).decode(errors="replace")[:2000]
    except (OSError, subprocess.TimeoutExpired):
        return "Lint unavailable"


def run_tests(code: str, tests: str, seconds: int) -> Check:
    start = monotonic()
    name = f"reflexcoder-{uuid4().hex}"
    args = [
        "docker",
        "run",
        "--name",
        name,
        "--pull=never",
        "--rm",
        "-i",
        "--init",
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--user=65534:65534",
        "--pids-limit=32",
        "--memory=256m",
        "--memory-swap=256m",
        "--cpus=1",
        "--ulimit=nofile=128:128",
        "--log-driver=none",
        "--tmpfs=/work:rw,nosuid,nodev,noexec,size=16m,mode=1777",
        IMAGE,
        str(seconds),
        "python",
        "-IB",
        "/runner.py",
    ]
    try:
        result = subprocess.run(
            args,
            input=json.dumps({"code": code, "tests": tests}).encode(),
            capture_output=True,
            timeout=seconds + 12,
        )
    except subprocess.TimeoutExpired:
        with suppress(OSError, subprocess.TimeoutExpired):
            subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=5)
        return Check(outcome="timeout", output="Docker exceeded its wall-clock deadline.")
    except OSError:
        return Check(
            outcome="unavailable",
            output="Docker is unavailable. Start Docker and build the runner.",
        )
    output = result.stdout.decode(errors="replace")[-8192:].strip()
    if result.returncode in (125, 126, 127):
        return Check(
            outcome="unavailable",
            output="Runner unavailable. Start Docker and run docker build -t reflexcoder-runner:1 runner",
        )
    outcome: Outcome
    if result.returncode in (124, 137):
        outcome, output = "timeout", "Execution hit its time or memory limit."
    elif (
        result.returncode == 0
        and re.search(r"\b[1-9]\d* passed\b", output)
        and not re.search(r"\d+ (skipped|xfailed|xpassed|deselected)", output)
    ):
        outcome = "passed"
    else:
        outcome = "failed"
        output = output or f"No passing test report (exit {result.returncode})."
    return Check(outcome=outcome, output=output, duration_ms=int((monotonic() - start) * 1000))
