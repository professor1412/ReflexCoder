import os

import pytest

from src.document_loader import Index, chunks
from src.storage import Store


def test_keyword_rank_and_citations(store):
    index = Index(store)
    assert index.sync() == index.sync()
    hit = index.search("factorial", k=1)[0]
    assert "factorial" in hit.title and hit.url.startswith("https://")
    assert not index.search("zzzzzz")


def test_update_index(store, tmp_path):
    note = tmp_path / "one.md"
    note.write_text("# Reference\nhttps://example.org\nalpha")
    index = Index(store)
    index.sync(tmp_path)
    note.write_text("# Reference\nhttps://example.org\nbeta")
    index.sync(tmp_path)
    assert not index.search("alpha") and len(index.search("beta")) == 1


def test_attached_sources_are_request_scoped(store):
    index = Index(store)
    index.sync()
    related = {"helpers.py": "def lookup_price():\n    return 4\n\ndef unused():\n    return 0"}
    hits = index.search("lookup_price", related)
    assert hits[0].title == "helpers.py lookup_price"
    assert "unused" not in hits[0].text
    assert not index.search("lookup_price")


def test_chunk_limit():
    assert [len(x) for x in chunks("x" * 2000)] == [1000, 1000, 240]


def test_sqlite_rejects_vector_search(store):
    with pytest.raises(ValueError):
        Index(store, True)


@pytest.mark.postgres
def test_postgres_vector_ranking(monkeypatch):
    if not os.getenv("TEST_DATABASE_URL"):
        pytest.skip("Provide TEST_DATABASE_URL to a disposable database")
    import numpy as np

    class Encoder:
        def passage_embed(self, notes):
            for note in notes:
                yield np.array(
                    [1.0, 0.0] + [0.0] * 382 if "factorial" in note else [0.0, 1.0] + [0.0] * 382
                )

        def query_embed(self, query):
            yield np.array([1.0, 0.0] + [0.0] * 382)

    monkeypatch.setattr("src.document_loader.embedder", Encoder)
    db = Store(os.environ["TEST_DATABASE_URL"])
    index = Index(db, True)
    index.sync()
    assert len(index.search("something", k=2)) == 2
    assert "factorial" in index.search("factorial", k=1)[0].title
    db.engine.dispose()
