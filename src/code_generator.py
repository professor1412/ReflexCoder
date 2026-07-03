import multiprocessing as mp
from langchain_core.prompts import ChatPromptTemplate
from langchain_huggingface.llms import HuggingFaceEndpoint
from langchain_huggingface.chat_models import ChatHuggingFace
from langchain_core.output_parsers import PydanticOutputParser
from langchain_core.tracers import LangChainTracer
from langsmith import Client
from typing import List, Tuple
from .models import CodeSolution
from .config import config

Message = Tuple[str, str]


def _exec_worker(code: str, queue: "mp.Queue") -> None:
    """Runs untrusted code in an isolated process and reports the outcome back."""
    try:
        exec(code, {})
        queue.put((True, ""))
    except Exception as e:
        queue.put((False, f"{type(e).__name__}: {e}"))


class CodeGenerator:
    def __init__(self, model: str = None, temperature: float = 0.1, max_new_tokens: int = None):
        self.model = model or config.default_model
        self.temperature = temperature
        self.max_new_tokens = max_new_tokens or config.max_new_tokens
        self.exec_timeout = config.exec_timeout_seconds

        # Raw text-generation endpoint for the underlying model.
        self.endpoint = HuggingFaceEndpoint(
            repo_id=self.model,
            temperature=temperature,
            max_new_tokens=self.max_new_tokens,
            huggingfacehub_api_token=config.huggingfacehub_api_token,
            task="text-generation",
        )
        # Chat wrapper applies the model's proper chat template (via HF's
        # chat-completion API) so instruct models like Qwen see well-formed
        # system/user turns instead of a flattened text blob.
        self.llm = ChatHuggingFace(llm=self.endpoint)

        self._setup_tracing()
        self._setup_parser_and_prompt()

    def _setup_tracing(self):
        self.tracer = None
        if config.langchain_tracing_v2 and config.langchain_api_key:
            try:
                self.langsmith_client = Client(api_key=config.langchain_api_key)
                self.tracer = LangChainTracer(project_name=config.langchain_project)
                print(f"LangChain tracing initialized for project: {config.langchain_project}")
            except Exception as e:
                print(f"Failed to initialize LangChain tracing: {e}")
                self.tracer = None
        else:
            print("LangChain tracing not configured")

    def _setup_parser_and_prompt(self):
        # Parser to enforce CodeSolution output
        self.parser = PydanticOutputParser(pydantic_object=CodeSolution)

        self.code_gen_prompt = ChatPromptTemplate.from_messages([
            (
                "system",
                "You are a coding assistant with expertise in LCEL, LangChain Expression Language.\n"
                "Here is a full set of LCEL documentation:\n-------\n{context}\n-------\n"
                "Answer the user question based on the provided documentation.\n"
                "Structure your answer exactly as described below:\n\n"
                "{format_instructions}\n\n"
                "User question:"
            ),
            ("placeholder", "{messages}"),
        ])

        # Chain: prompt -> chat model -> parser
        self.code_gen_chain = self.code_gen_prompt | self.llm | self.parser

        self.reflect_prompt = ChatPromptTemplate.from_messages([
            (
                "system",
                "You are a coding assistant with expertise in LCEL, LangChain Expression Language.\n"
                "Here is a full set of LCEL documentation:\n-------\n{context}\n-------\n"
                "A previous code solution attempted to answer the user's question but failed "
                "the import or execution check below. Reflect on the failure: identify the "
                "likely root cause and describe concretely what should change in the next "
                "attempt. Keep it to a short paragraph; do not repeat the full code.\n\n"
                "User question:"
            ),
            ("placeholder", "{messages}"),
        ])
        self.reflect_chain = self.reflect_prompt | self.llm

    def generate_code(self, context: str, messages: List[Message]) -> CodeSolution:
        # Inject format_instructions from parser
        format_instructions = self.parser.get_format_instructions()
        inputs = {
            "context": context,
            "messages": messages,
            "format_instructions": format_instructions,
        }
        if self.tracer:
            return self.code_gen_chain.invoke(
                inputs,
                config={"callbacks": [self.tracer]}
            )
        else:
            return self.code_gen_chain.invoke(inputs)

    def reflect(self, context: str, messages: List[Message]) -> str:
        """Ask the model to diagnose the last failure, without enforcing structured output."""
        inputs = {"context": context, "messages": messages}
        if self.tracer:
            result = self.reflect_chain.invoke(inputs, config={"callbacks": [self.tracer]})
        else:
            result = self.reflect_chain.invoke(inputs)
        return result.content

    def _run_with_timeout(self, code: str) -> Tuple[bool, str]:
        """Executes `code` in a separate process so a hang or crash in
        LLM-generated code can't take down the assistant."""
        queue: mp.Queue = mp.Queue()
        process = mp.Process(target=_exec_worker, args=(code, queue))
        process.start()
        process.join(self.exec_timeout)

        if process.is_alive():
            process.terminate()
            process.join(5)
            if process.is_alive():
                process.kill()
                process.join()
            return False, f"Execution timed out after {self.exec_timeout} seconds"

        try:
            return queue.get(timeout=5)
        except Exception:
            return False, f"Execution process exited unexpectedly (exit code {process.exitcode})"

    def check_imports(self, imports: str) -> Tuple[bool, str]:
        return self._run_with_timeout(imports)

    def check_execution(self, imports: str, code: str) -> Tuple[bool, str]:
        return self._run_with_timeout(imports + "\n" + code)
