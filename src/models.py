from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .config import Provider

Mode = Literal["generate", "debug", "review", "tests"]
Status = Literal["passed", "failed", "unverified", "reviewed", "tests_generated", "error"]


class CodeSolution(BaseModel):
    prefix: str = Field(min_length=1, max_length=4000)
    imports: str = Field(max_length=4000)
    code: str = Field(min_length=1, max_length=24000)

    @property
    def source(self):
        return (self.imports.strip() + "\n\n" + self.code.strip()).strip() + "\n"


class TestSuite(BaseModel):
    tests: str = Field(min_length=1, max_length=16000)


class Analysis(BaseModel):
    explanation: str = Field(min_length=1, max_length=4000)


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str = Field(min_length=3, max_length=3000)
    mode: Mode = "generate"
    provider: Provider | None = None
    code: str = Field("", max_length=24000)
    tests: str = Field("", max_length=16000)
    max_iterations: int = Field(3, ge=1, le=5)
    reflect: bool = False
    retrieve: bool = True
    execute: bool = True
    parent_id: str | None = Field(None, pattern="^[a-f0-9]{32}$")
    files: dict[str, str] = Field(default_factory=dict, max_length=12)

    @model_validator(mode="after")
    def validate_inputs(self):
        if len(self.question.strip()) < 3:
            raise ValueError("Describe the coding task.")
        if self.mode != "generate" and not self.code.strip():
            raise ValueError("Supply Python source for this mode.")
        if self.mode == "tests" and self.tests:
            raise ValueError("Remove existing tests before generating a test suite.")
        if sum(len(code) for code in self.files.values()) > 80000 or any(
            not name.endswith(".py") or len(name) > 160 for name in self.files
        ):
            raise ValueError("Attach at most 80,000 characters of Python source.")
        return self


class Source(BaseModel):
    title: str
    url: str = ""
    text: str
    score: float = 0


Outcome = Literal["passed", "failed", "timeout", "unavailable", "reviewed"]


class Check(BaseModel):
    outcome: Outcome
    output: str
    duration_ms: int = 0


class Attempt(BaseModel):
    code: str
    explanation: str
    check: Check
    lint: str = ""
    reflection: str = ""


class Run(BaseModel):
    id: str
    created_at: str
    request: Request
    model: str
    status: Status = "error"
    sources: list[Source] = Field(default_factory=list)
    tests: str = ""
    attempts: list[Attempt] = Field(default_factory=list)
    message: str = ""
    elapsed_ms: int = 0
    calls: int = 0
    tokens: int | None = None
    stages: list[str] = Field(default_factory=list)
