import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# src.config builds a Config() singleton at import time, which requires
# HUGGINGFACEHUB_API_TOKEN to be set. load_dotenv() (also called at import
# time) never overrides already-set env vars, so setting these here first
# keeps the test suite hermetic -- no real .env file or network access needed.
os.environ.setdefault("HUGGINGFACEHUB_API_TOKEN", "test-token-for-unit-tests")
os.environ.setdefault("LANGCHAIN_TRACING_V2", "false")
