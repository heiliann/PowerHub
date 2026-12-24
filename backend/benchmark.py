"""Short PostgreSQL benchmark. All generated rows belong to an isolated schema."""

import json
import math
import secrets
import statistics
import time
import uuid
from datetime import timedelta
from pathlib import Path

import psutil
from fastapi.testclient import TestClient
from sqlalchemy import event, text
from sqlmodel import Session, SQLModel, select

from . import domain
from .api import Create, app, create
from .db import Sample, User, engine, owned
from .security import create_access_token


def times(fn, n=15):
    result = []
    for _ in range(n):
        t = time.perf_counter()
        fn()
        result.append((time.perf_counter() - t) * 1000)
    return {
        "mean": round(statistics.mean(result), 3),
        "p95": round(sorted(result)[math.ceil(n * 0.95) - 1], 3),
    }


def run():
    assert engine.dialect.name == "postgresql"
    schema = "bench_" + uuid.uuid4().hex
    with engine.begin() as con:
        con.execute(text("create schema " + schema))
    engine.dispose()

    @event.listens_for(engine, "connect")
    def configure(dbapi, record):
        dbapi.execute("set search_path to " + schema)
        dbapi.commit()

    info = []
    cache = domain.cache
    proc = psutil.Process()
    try:
        SQLModel.metadata.create_all(engine)
        with Session(engine, expire_on_commit=False) as s, TestClient(app) as client:
            for n in (10, 50, 100):
                u = User(
                    email=f"bench{n}@example.com", hashed_password=secrets.token_hex(32)
                )
                s.add(u)
                s.commit()
                create(Create(name="bench", count=n), u, s)
                ds = owned(s, u.id)
                sent = ok = 0
                lat = []
                prev = {}
                domain.cache = cache
                proc.cpu_percent()
                start = time.monotonic()
                for i in range(3):
                    time.sleep(max(0, start + i * 5 - time.monotonic()))
                    for d in ds:
                        r = domain.simulate(d, prev.get(d.id), time.time())
                        sent += 1
                        if domain.ingest(s, d.id, r):
                            ok += 1
                            prev[d.id] = s.get(Sample, r.id)
                            lat.append((time.time() - r.ts) * 1000)
                cpu = proc.cpu_percent()
                headers = {
                    "Authorization": "Bearer "
                    + create_access_token(f"{u.id}:0", timedelta(minutes=5))
                }

                def request():
                    client.get("/api/state", headers=headers).raise_for_status()

                record = dict(
                    n=n,
                    sent=sent,
                    processed=ok,
                    error_pct=(sent - ok) * 100 / sent,
                    mean_latency_ms=round(statistics.mean(lat), 3),
                    cpu_pct=cpu,
                    rss_mb=round(proc.memory_info().rss / 2**20, 2),
                )
                for name, store in [("db", None), ("redis", cache)]:
                    if name == "redis" and store is None:
                        continue
                    domain.cache = store
                    request()
                    if store is not None:
                        assert domain.cached(ds[0])
                    record[name] = times(request)
                record["query"] = times(
                    lambda: s.exec(
                        select(Sample).where(Sample.device == ds[-1].id)
                    ).all()
                )
                info.append(record)
            s.execute(
                text(
                    "create temp table probe as select i%100 as d,i as ts from generate_series(1,100000) i"
                )
            )
            s.execute(text("analyze probe"))

            def probe():
                s.execute(
                    text("select ts from probe where d=44 and ts>95000 order by ts")
                ).all()

            probe()
            before = times(probe)
            s.execute(text("create index probe_ix on probe(d,ts)"))
            probe()
            after = times(probe)
            result = dict(runs=info, unindexed=before, indexed=after)
            Path("docs/benchmark.json").write_text(json.dumps(result, indent=2) + "\n")
    finally:
        domain.cache = cache
        with engine.begin() as con:
            con.execute(text("drop schema " + schema + " cascade"))


if __name__ == "__main__":
    run()
