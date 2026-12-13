"""Index trusted local notes. User-attached source stays out of the shared index."""

import ast
import hashlib
import math
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

from sqlalchemy import delete, insert, select, update

from .models import Source
from .storage import Store, documents

NOTES = Path(__file__).with_name("references")


@lru_cache(maxsize=1)
def embedder():
    from fastembed import TextEmbedding

    return TextEmbedding("BAAI/bge-small-en-v1.5", threads=2)


def chunks(text: str, size=1000):
    for start in range(0, len(text), size - 120):
        if part := text[start : start + size].strip():
            yield part
        if start + size >= len(text):
            break


def local_sources(files):
    for filename, code in files.items():
        try:
            parts = ast.parse(code).body
        except (SyntaxError, ValueError, RecursionError):
            parts = []
        blocks = [
            (getattr(node, "name", ""), ast.get_source_segment(code, node))
            for node in parts
            if isinstance(node, (ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef))
        ]
        for name, body in blocks or [("", code)]:
            for piece in chunks(body or ""):
                yield Source(title=(filename + " " + name).strip(), text=piece)


def terms(text):
    return [
        term
        for term in re.findall(r"[a-z0-9]+", text.lower())
        if len(term) > 1
        and term
        not in {
            "the",
            "of",
            "in",
            "is",
            "to",
            "an",
            "and",
            "for",
            "on",
            "that",
            "it",
            "with",
            "from",
            "this",
            "as",
            "def",
            "return",
            "write",
            "function",
            "python",
        }
    ]


def ranked(query, items):
    counts = [Counter(terms(item.title + " " + item.text)) for item in items]
    avg = sum(c.total() for c in counts) / max(len(items), 1) or 1
    weights = {
        word: math.log((len(items) + 1) / (0.5 + sum(word in c for c in counts)))
        for word in set(terms(query))
    }
    scores = {
        i: sum(
            w * c[t] * 2.2 / (c[t] + 1.2 * (0.25 + 0.75 * c.total() / avg))
            for t, w in weights.items()
        )
        for i, c in enumerate(counts)
    }
    return [i for i in sorted(scores, key=scores.get, reverse=True) if scores[i] > 0]


class Index:
    def __init__(self, store: Store, semantic=False):
        self.store = store
        self.semantic = semantic
        if semantic and not store.postgres:
            raise ValueError("Semantic search requires PostgreSQL with pgvector.")

    def sync(self, folder=NOTES):
        index = {}
        for file in sorted(folder.glob("*.md")):
            title, url, body = file.read_text(encoding="utf-8").split("\n", 2)
            for part in chunks(body):
                key = hashlib.sha256((title + "\n" + url + "\n" + part).encode()).hexdigest()
                index[key] = dict(id=key, title=title.lstrip("# "), url=url.strip(), body=part)
        if not index:
            raise ValueError("No reference notes to index.")
        with self.store.engine.begin() as db:
            current = dict(
                db.execute(select(documents.c.id, documents.c.embedding.is_not(None))).all()
            )
            for key in current.keys() - index.keys():
                db.execute(delete(documents).where(documents.c.id == key))
            for key in index.keys() - current.keys():
                db.execute(insert(documents).values(**index[key]))
            if self.semantic:
                missing = [key for key in index if not current.get(key)]
                if missing:
                    vectors = embedder().passage_embed([index[k]["body"] for k in missing])
                    for key, vec in zip(missing, vectors, strict=True):
                        db.execute(
                            update(documents)
                            .where(documents.c.id == key)
                            .values(embedding=vec.tolist())
                        )
        return len(index)

    def search(self, query: str, files=None, k=4):
        with self.store.engine.connect() as db:
            rows = db.execute(
                select(
                    documents.c.id, documents.c.title, documents.c.url, documents.c.body
                ).order_by(documents.c.id)
            ).all()
            items = [Source(title=row.title, url=row.url, text=row.body) for row in rows]
            items.extend(local_sources(files or {}))
            rankings = [ranked(query, items)]
            if self.semantic:
                vec = next(embedder().query_embed(query)).tolist()
                ids = db.scalars(
                    select(documents.c.id)
                    .where(documents.c.embedding.is_not(None))
                    .order_by(documents.c.embedding.cosine_distance(vec))
                    .limit(k)
                )
                positions = {row.id: i for i, row in enumerate(rows)}
                rankings.append([positions[key] for key in ids])
        scores: dict[int, float] = {}
        for ranking in rankings:
            for pos, i in enumerate(ranking):
                scores[i] = scores.get(i, 0) + 1 / (60 + pos + 1)
        return [
            items[i].model_copy(update={"score": round(score, 6)})
            for i, score in sorted(scores.items(), key=lambda item: -item[1])[:k]
        ]
