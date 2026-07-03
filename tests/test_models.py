import pytest
from pydantic import ValidationError

from src.models import CodeSolution


def test_code_solution_requires_all_fields():
    with pytest.raises(ValidationError):
        CodeSolution(prefix="only a prefix")


def test_code_solution_holds_given_values():
    solution = CodeSolution(
        prefix="Use RunnablePassthrough to pass input through unchanged.",
        imports="from langchain_core.runnables import RunnablePassthrough",
        code="chain = RunnablePassthrough()",
    )
    assert solution.prefix.startswith("Use RunnablePassthrough")
    assert "RunnablePassthrough" in solution.imports
    assert "chain" in solution.code
