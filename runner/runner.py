"""Inside an ephemeral runner only. No application secrets or host mounts."""

import json
import os
import subprocess
import sys
from pathlib import Path

request = json.load(sys.stdin)
Path("solution.py").write_text(request["code"], encoding="utf-8")
Path("test_solution.py").write_text(request["tests"], encoding="utf-8")
env = {
    "PATH": os.defpath,
    "HOME": "/work",
    "TMPDIR": "/work",
    "PYTHONDONTWRITEBYTECODE": "1",
    "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
}
with open("report", "w+b") as report:
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
            "--tb=short",
            "--disable-warnings",
            "test_solution.py",
        ],
        env=env,
        stdout=report,
        stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL,
    )
    size = report.tell()
    report.seek(max(size - 8192, 0))
    print(report.read().decode("utf-8", errors="replace"))
sys.exit(result.returncode)
