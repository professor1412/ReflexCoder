from types import SimpleNamespace

import src.document_loader as document_loader_module
from src.document_loader import DocumentLoader


class _FakeRecursiveUrlLoader:
    """Stands in for langchain's RecursiveUrlLoader so tests don't hit the network."""

    last_kwargs = {}

    def __init__(self, **kwargs):
        _FakeRecursiveUrlLoader.last_kwargs = kwargs

    def load(self):
        return [
            SimpleNamespace(page_content="B content", metadata={"source": "https://x/b"}),
            SimpleNamespace(page_content="A content", metadata={"source": "https://x/a"}),
        ]


def test_default_max_depth_is_shallow():
    loader = DocumentLoader()
    assert loader.max_depth == 2


def test_load_lcel_docs_sorts_descending_and_concatenates(monkeypatch):
    monkeypatch.setattr(document_loader_module, "RecursiveUrlLoader", _FakeRecursiveUrlLoader)
    loader = DocumentLoader()

    result = loader.load_lcel_docs("https://x")

    assert result.index("B content") < result.index("A content")
    assert "---" in result


def test_load_lcel_docs_honors_configured_max_depth(monkeypatch):
    # Regression test: load_lcel_docs used to hardcode max_depth=2 and ignore
    # the value passed into the constructor.
    monkeypatch.setattr(document_loader_module, "RecursiveUrlLoader", _FakeRecursiveUrlLoader)
    loader = DocumentLoader(max_depth=5)

    loader.load_lcel_docs("https://x")

    assert _FakeRecursiveUrlLoader.last_kwargs["max_depth"] == 5


def test_load_custom_docs_concatenates_multiple_urls(monkeypatch):
    monkeypatch.setattr(document_loader_module, "RecursiveUrlLoader", _FakeRecursiveUrlLoader)
    loader = DocumentLoader()

    result = loader.load_custom_docs(["https://x", "https://y"])

    assert "B content" in result and "A content" in result
