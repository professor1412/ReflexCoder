from typing import Literal, get_args

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

Provider = Literal["demo", "huggingface", "ollama", "gemini"]
PROVIDERS = get_args(Provider)


class Config(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    provider: Provider = "demo"
    default_model: str = "Qwen/Qwen2.5-72B-Instruct"
    huggingfacehub_api_token: SecretStr | None = None
    gemini_api_key: SecretStr | None = None
    gemini_model: str = Field(default="gemini-3.1-flash-lite", pattern=r"^[A-Za-z0-9._-]+$")
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5-coder:1.5b"
    max_iterations: int = Field(default=3, ge=1, le=5)
    max_new_tokens: int = Field(default=768, ge=256, le=8192)
    exec_timeout_seconds: int = Field(default=10, ge=1, le=60)
    database_url: str = "sqlite:///reflexcoder.sqlite3"
    semantic_search: bool = False
    execution_enabled: bool = True
    api_key: SecretStr | None = None
    api_url: str = "http://127.0.0.1:8000"
    langchain_tracing_v2: bool = False
    langchain_api_key: SecretStr | None = None
    langchain_project: str = "reflexcoder"

    @property
    def model(self):
        return {
            "demo": "Built-in examples",
            "huggingface": self.default_model,
            "ollama": self.ollama_model,
            "gemini": self.gemini_model,
        }[self.provider]
