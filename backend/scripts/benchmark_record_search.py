"""专家病历列表微基准。只用内存 SQLite 与合成数据，不读写业务库。"""
from __future__ import annotations

import sys
import tracemalloc
from pathlib import Path
from statistics import median
from time import perf_counter

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db import Base  # noqa: E402
from app.models import Feedback, Record, Treatment  # noqa: E402
from app.services.record_service import search  # noqa: E402


def main() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(Record.__table__.insert(),
                     [{"id": i, "diagnosis_no": f"R{i}"} for i in range(1, 10_001)])
        conn.execute(Feedback.__table__.insert(),
                     [{"record_id": i, "rating": score}
                      for i in range(2, 10_001, 2) for score in (3, 4)])
        conn.execute(Treatment.__table__.insert(),
                     [{"record_id": i} for i in range(5, 10_001, 5)])

    queries = 0

    @event.listens_for(engine, "before_cursor_execute")
    def count(*_args):
        nonlocal queries
        queries += 1

    with Session(engine) as db:
        def run():
            return search(db, keyword="", limit=50, feedback="")

        assert [row["id"] for row in run()] == list(range(10_000, 9950, -1))
        times = []
        for _ in range(9):
            queries = 0
            start = perf_counter()
            run()
            times.append((perf_counter() - start) * 1000)
        print(f"检索最新 50 条：{queries} 次 SQL，预热后 9 次中位数 {median(times):.3f} ms")
        tracemalloc.start()
        run()
        print(f"单次 Python 分配峰值：{tracemalloc.get_traced_memory()[1] / 1024:.1f} KiB")
        tracemalloc.stop()
        rated = search(db, keyword="", limit=50, feedback="rated")
        print(f"按已评过滤：{len(rated)} / 50 条，预期 50 条")


if __name__ == "__main__":
    main()
