from typing import Dict, Any
from langgraph.graph import END, StateGraph, START
from langchain_core.tracers import LangChainTracer
from .models import GraphState
from .code_generator import CodeGenerator
from .config import config

class LangGraphCodeAssistant:
    def __init__(self, context: str, model: str = None):
        self.context = context
        self.code_generator = CodeGenerator(model=model)
        self.max_iterations = config.max_iterations
        self.reflection_mode = config.reflection_mode
        self.workflow = self._build_workflow()

    def _build_workflow(self) -> StateGraph:
        workflow = StateGraph(GraphState)
        workflow.add_node("generate", self._generate)
        workflow.add_node("check_code", self._code_check)
        workflow.add_node("reflect", self._reflect)

        workflow.add_edge(START, "generate")
        workflow.add_edge("generate", "check_code")
        workflow.add_conditional_edges(
            "check_code",
            self._decide_to_finish,
            {
                "end": END,
                "reflect": "reflect",
                "generate": "generate",
            },
        )
        workflow.add_edge("reflect", "generate")
        return workflow.compile()

    def _generate(self, state: GraphState) -> Dict[str, Any]:
        print("---GENERATING CODE SOLUTION---")
        messages = state["messages"]
        iterations = state["iterations"]
        error = state["error"]
        if error == "yes":
            messages += [
                ("user", "Now, try again. Invoke the code tool to structure the output with a prefix, imports, and code block:")
            ]
        code_solution = self.code_generator.generate_code(self.context, messages)
        messages += [
            ("assistant", f"{code_solution.prefix} \n Imports: {code_solution.imports} \n Code: {code_solution.code}")
        ]
        iterations += 1
        return {"generation": code_solution, "messages": messages, "iterations": iterations}

    def _code_check(self, state: GraphState) -> Dict[str, Any]:
        print("---CHECKING CODE---")
        code_solution = state["generation"]
        messages = state["messages"]
        iterations = state["iterations"]
        imports = code_solution.imports
        code = code_solution.code

        import_valid, import_error = self.code_generator.check_imports(imports)
        if not import_valid:
            error_message = [("user", f"Your solution failed the import test: {import_error}")]
            messages += error_message
            return {
                "generation": code_solution,
                "messages": messages,
                "iterations": iterations,
                "error": "yes",
            }

        exec_valid, exec_error = self.code_generator.check_execution(imports, code)
        if not exec_valid:
            error_message = [("user", f"Your solution failed the code execution test: {exec_error}")]
            messages += error_message
            return {
                "generation": code_solution,
                "messages": messages,
                "iterations": iterations,
                "error": "yes",
            }

        return {
            "generation": code_solution,
            "messages": messages,
            "iterations": iterations,
            "error": "no",
        }

    def _reflect(self, state: GraphState) -> Dict[str, Any]:
        print("---REFLECTING ON ERRORS---")
        messages = state["messages"]
        code_solution = state["generation"]
        reflection = self.code_generator.reflect(self.context, messages)
        messages += [("assistant", f"Reflection on the previous failure: {reflection}")]
        return {
            "generation": code_solution,
            "messages": messages,
            "iterations": state["iterations"],
        }

    def _decide_to_finish(self, state: GraphState) -> str:
        error = state["error"]
        iterations = state["iterations"]
        if error == "no" or iterations == self.max_iterations:
            return "end"
        return "reflect" if self.reflection_mode == "reflect" else "generate"

    def generate_solution(self, question: str) -> Dict[str, Any]:
        initial_state = {
            "messages": [("user", question)],
            "iterations": 0,
            "error": ""
        }
        if config.langchain_tracing_v2 and config.langchain_api_key:
            try:
                tracer = LangChainTracer(project_name=config.langchain_project)
                result = self.workflow.invoke(initial_state, config={"callbacks": [tracer]})
            except Exception as e:
                print(f"Warning: Failed to use tracer: {e}")
                result = self.workflow.invoke(initial_state)
        else:
            result = self.workflow.invoke(initial_state)
        return result