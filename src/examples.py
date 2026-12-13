"""Deliberately flawed starting points and scripted repairs for the key-free tour."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Example:
    question: str
    original: str
    fixed: str
    tests: str
    diagnosis: str


EXAMPLES = {
    "Factorial": Example(
        "Implement factorial(n) for non-negative integers. Raise ValueError for negative inputs.",
        "def factorial(n):\n    return n * n\n",
        """def factorial(n):
    if n < 0:
        raise ValueError("Expected a non-negative integer")
    result = 1
    for value in range(2, n + 1):
        result *= value
    return result
""",
        """import pytest
from solution import factorial


@pytest.mark.parametrize("n, expected", [(0, 1), (1, 1), (5, 120), (6, 720)])
def test_factorial(n, expected):
    assert factorial(n) == expected


def test_negative():
    with pytest.raises(ValueError):
        factorial(-1)
""",
        "Squaring n is not a factorial. Start the product at one, include n and reject negatives.",
    ),
    "Stable deduplication": Example(
        "Implement unique(values) to remove duplicate integers while preserving first occurrence order.",
        "def unique(values):\n    return sorted(set(values))\n",
        "def unique(values):\n    return list(dict.fromkeys(values))\n",
        """from solution import unique


def test_order():
    assert unique([3, 2, 3, 1]) == [3, 2, 1]


def test_empty():
    assert unique([]) == []
""",
        "Sorting loses the order of first occurrence. A dictionary preserves insertion order.",
    ),
    "Average": Example(
        "Implement average(values) for a list of numbers. Return None for an empty list.",
        "def average(values):\n    return sum(values) / len(values)\n",
        "def average(values):\n    return sum(values) / len(values) if values else None\n",
        """from solution import average


def test_empty():
    assert average([]) is None


def test_values():
    assert average([2, 3]) == 2.5
    assert average([-2, 2]) == 0
""",
        "An empty list causes division by zero. Check for emptiness before dividing.",
    ),
}
