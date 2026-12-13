"""Start the local API and UI together. Ctrl+C closes both processes."""

import subprocess
import sys
import time

import httpx

from .config import Config


def main():
    config = Config()
    url = httpx.URL(config.api_url)
    if url.host not in ("localhost", "127.0.0.1") or url.scheme != "http" or not url.port:
        raise SystemExit("Choose a loopback HTTP API_URL with an explicit port for local launch.")
    api = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "src.api:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(url.port),
        ]
    )
    ui = None
    try:
        with httpx.Client(timeout=1) as client:
            while api.poll() is None:
                try:
                    if client.get(config.api_url.rstrip("/") + "/health").is_success:
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(0.5)
        if api.poll() is not None:
            raise SystemExit("API startup failed. Check the error above.")
        ui = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "streamlit",
                "run",
                "src/app.py",
                "--server.address",
                "127.0.0.1",
                "--server.headless",
                "true",
            ]
        )
        while api.poll() is None and ui.poll() is None:
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        for process in (ui, api):
            if process is not None and process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


if __name__ == "__main__":
    main()
