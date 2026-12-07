import argparse
import asyncio
import hashlib
import json
import statistics
import time
import tracemalloc

from sqlalchemy import event, insert, text

from mypackage import database, models
from mypackage.main import app

queries = []


@event.listens_for(database.engine, "before_cursor_execute")
def count_query(conn, cursor, statement, parameters, context, executemany):
    queries.append(statement)


def seed(users):
    database.drop_db()
    database.init_db()
    with database.engine.begin() as conn:
        conn.execute(
            insert(models.User),
            [
                {"id": u, "email": f"user{u}@example.com", "password": "x"}
                for u in range(1, users + 1)
            ],
        )
        conn.execute(
            insert(models.Item),
            [
                {"title": f"Item {u}-{i}", "description": "x" * 60, "owner_id": u}
                for u in range(1, users + 1)
                for i in range(5)
            ],
        )
        conn.execute(text("ANALYZE"))


async def get(path):
    raw_path, _, query = path.partition("?")
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": raw_path,
        "raw_path": raw_path.encode(),
        "query_string": query.encode(),
        "headers": [],
        "client": ("127.0.0.1", 0),
        "server": ("localhost", 80),
        "root_path": "",
    }
    result = {"status": 0, "bytes": 0, "sha": hashlib.sha256()}

    requested = False

    async def receive():
        nonlocal requested
        if requested:
            await asyncio.sleep(3600)
        requested = True
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        if message["type"] == "http.response.start":
            result["status"] = message["status"]
        elif message["type"] == "http.response.body":
            body = message.get("body", b"")
            result["bytes"] += len(body)
            result["sha"].update(body)

    await app(scope, receive, send)
    return result


def measure(path, runs):
    timings = []
    for _ in range(runs):
        queries.clear()
        start = time.perf_counter()
        result = asyncio.run(get(path))
        timings.append((time.perf_counter() - start) * 1000)
        assert result["status"] == 200, path
    query_count = len(queries)

    tracemalloc.start()
    asyncio.run(get(path))
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()

    return {
        "latency_ms": round(statistics.median(timings)),
        "queries": query_count,
        "peak_memory_mb": round(peak / 1_048_576, 1),
        "response_mb": round(result["bytes"] / 1_048_576, 2),
        "sha256": result["sha"].hexdigest()[:12],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--users", type=int, default=2000)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--out")
    args = parser.parse_args()

    seed(args.users)
    print(f"{args.users} users, {args.users * 5} items")
    results = {}
    for fmt in ("json", "csv"):
        results[fmt] = measure(f"/api/users/report?fmt={fmt}", args.runs)
        print(fmt, results[fmt])

    if args.out:
        with open(args.out, "w") as f:
            json.dump({"users": args.users, **results}, f, indent=2)
        print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
