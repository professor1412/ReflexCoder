import os
from typing import Optional
from dotenv import load_dotenv

load_dotenv()

class Config:
    def __init__(self):
        self.huggingfacehub_api_token: str = os.getenv("HUGGINGFACEHUB_API_TOKEN", "")
        self.langchain_api_key: Optional[str] = os.getenv("LANGCHAIN_API_KEY")
        self.langchain_tracing_v2: bool = os.getenv("LANGCHAIN_TRACING_V2", "false").lower() == "true"
        self.langchain_project: str = os.getenv("LANGCHAIN_PROJECT", "langgraph-code-assistant")
        self.default_model: str = os.getenv("DEFAULT_MODEL", "Qwen/Qwen2.5-72B-Instruct")
        self.max_iterations: int = int(os.getenv("MAX_ITERATIONS", "3"))
        self.reflection_mode: str = os.getenv("REFLECTION_MODE", "do_not_reflect")
        self.max_new_tokens: int = int(os.getenv("MAX_NEW_TOKENS", "1024"))
        self.exec_timeout_seconds: int = int(os.getenv("EXEC_TIMEOUT_SECONDS", "10"))

        self._setup_langchain_tracing()

        if not self.huggingfacehub_api_token:
            raise ValueError("HUGGINGFACEHUB_API_TOKEN is required. Set it in your .env file.")

    def _setup_langchain_tracing(self):
        if self.langchain_tracing_v2 and self.langchain_api_key:
            os.environ["LANGCHAIN_TRACING_V2"] = "true"
            os.environ["LANGCHAIN_API_KEY"] = self.langchain_api_key
            os.environ["LANGCHAIN_PROJECT"] = self.langchain_project
            print(f"LangChain tracing enabled for project: {self.langchain_project}")
        else:
            print("LangChain tracing disabled")

    def validate(self) -> bool:
        return bool(self.huggingfacehub_api_token)

config = Config()