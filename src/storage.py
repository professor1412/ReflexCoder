from collections import Counter
from statistics import mean

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    JSON,
    Column,
    MetaData,
    String,
    Table,
    create_engine,
    delete,
    insert,
    select,
    text,
)

from .models import Run

metadata = MetaData()
runs = Table(
    "runs",
    metadata,
    Column("id", String, primary_key=True),
    Column("created", String, index=True),
    Column("data", JSON, nullable=False),
)
documents = Table(
    "documents",
    metadata,
    Column("id", String, primary_key=True),
    Column("title", String),
    Column("url", String),
    Column("body", String),
    Column("embedding", Vector(384).with_variant(JSON, "sqlite")),
)


class Store:
    def __init__(self, url: str):
        self.engine = create_engine(url, pool_pre_ping=True)
        self.postgres = self.engine.dialect.name == "postgresql"
        if self.postgres:
            with self.engine.begin() as db:
                db.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        metadata.create_all(self.engine)

    def save(self, run: Run):
        with self.engine.begin() as db:
            db.execute(
                insert(runs).values(
                    id=run.id, created=run.created_at, data=run.model_dump(mode="json")
                )
            )

    def get(self, run_id: str):
        with self.engine.connect() as db:
            data = db.scalar(select(runs.c.data).where(runs.c.id == run_id))
        return Run.model_validate(data) if data else None

    def remove(self, run_id: str):
        with self.engine.begin() as db:
            return db.execute(delete(runs).where(runs.c.id == run_id)).rowcount

    def recent(self, limit=30):
        with self.engine.connect() as db:
            return [
                Run.model_validate(row)
                for row in db.scalars(
                    select(runs.c.data).order_by(runs.c.created.desc()).limit(limit)
                )
            ]

    def metrics(self):
        records = self.recent(200)
        evaluated = [r for r in records if r.status in {"passed", "failed"}]
        first = sum(r.attempts[0].check.outcome == "passed" for r in evaluated)
        passed = sum(r.status == "passed" for r in evaluated)
        return {
            "runs": len(records),
            "statuses": dict(Counter(r.status for r in records)),
            "evaluated": len(evaluated),
            "first_pass": first,
            "passed": passed,
            "repaired": passed - first,
            "mean_ms": round(mean(r.elapsed_ms for r in records)) if records else 0,
        }
