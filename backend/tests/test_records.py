"""病历 HTTP 契约与失败回滚；只使用临时附件、内存 SQLite 和虚构用户。"""
from __future__ import annotations

import hashlib
import sys
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi import FastAPI, UploadFile
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.api import expert, records  # noqa: E402
from app.core.errors import ValidationFailed  # noqa: E402
from app.core.guards import current_user  # noqa: E402
from app.core.handlers import register_exception_handlers  # noqa: E402
from app.db import Base, get_db  # noqa: E402
from app.infra import storage  # noqa: E402
from app.models import (  # noqa: E402
    Consultation,
    Feedback,
    Prescription,
    Record,
    Treatment,
    User,
)
from app.repositories import catalog_repo  # noqa: E402

SAVE = "/v1/save_full_record/"
SEARCH = "/v1/expert/search"
KEY = {"Idempotency-Key": "test-key"}
FILE = ("files", ("sample.jpg", b"fake", "image/jpeg"))


class RecordTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.files = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(storage, "UPLOAD_DIR", self.files))
        engine = create_engine("sqlite://", poolclass=StaticPool,
                               connect_args={"check_same_thread": False})
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)
        self.db = self.enterContext(Session(engine, expire_on_commit=False))
        self.user = User(id=1, username="test", role="expert", password_hash="")
        self.db.add(self.user)
        self.db.commit()
        self.app = FastAPI()
        register_exception_handlers(self.app)
        self.app.include_router(records.router)
        self.app.include_router(expert.router)
        self.app.dependency_overrides[get_db] = lambda: self.db
        self.app.dependency_overrides[current_user] = lambda: self.user
        self.client = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=self.app), base_url="http://test",
        ))

    async def test_filter_before_limit_latest_and_keyword(self):
        self.db.add_all(Record(id=i, diagnosis_no=f"R{i}", sheep_id="group")
                        for i in (1, 2, 3, 4))
        self.db.add_all([
            Feedback(record_id=1, rating=1), Feedback(record_id=1, rating=4),
            Feedback(record_id=2, rating=0), Feedback(record_id=3, rating=2),
            Feedback(record_id=3, rating=None),
        ])
        self.db.commit()
        params = {"feedback": "rated", "limit": 2, "keyword": "group"}
        rows = (await self.client.get(SEARCH, params=params)).json()
        self.assertEqual([(r["id"], r["rating"]) for r in rows], [(2, 0), (1, 4)])
        params["feedback"] = "unrated"
        rows = (await self.client.get(SEARCH, params=params)).json()
        self.assertEqual([r["id"] for r in rows], [4, 3])
        self.assertEqual((await self.client.get(SEARCH, params={"keyword": "absent"})).json(), [])

    async def test_summary_count_and_fixed_query_budget(self):
        self.db.add(Record(id=1, diagnosis_no="R1"))
        self.db.add_all([Treatment(record_id=1), Treatment(record_id=1)])
        self.db.commit()
        queries = []

        @event.listens_for(self.db.bind, "before_cursor_execute")
        def count(_conn, _cursor, sql, *_args):
            queries.append(sql)

        rows = (await self.client.get(SEARCH)).json()
        self.assertEqual(len(queries), 1)
        self.assertEqual(rows[0]["treatmentCount"], 2)
        self.assertEqual(set(rows[0]), {"id", "sheepId", "diagnosisNo", "aiSummaryDiagnosis",
                                        "createdAt", "treatmentCount", "agentMode", "rating"})

    async def test_detail_preserves_treatments_without_prescription(self):
        self.db.add(Record(id=1, diagnosis_no="R1"))
        self.db.add(Prescription(id=9, name="sample"))
        self.db.add_all([Treatment(record_id=1, prescription_id=9),
                         Treatment(record_id=1, prescription_id=999)])
        self.db.commit()
        data = (await self.client.get("/v1/expert/detail/1")).json()
        self.assertEqual([t["prescriptionName"] for t in data["treatments"]], ["sample", ""])

    async def test_invalid_or_unowned_session(self):
        self.user.role = "user"
        self.db.add(Consultation(session_no="S1", id=1, user_id=2))
        self.db.commit()
        for sid, code in (("bad", 422), ("-1", 422), ("9", 404), ("1", 403)):
            with self.subTest(sid=sid):
                resp = await self.client.post(SAVE, data={"sessionId": sid}, files=[FILE])
                self.assertEqual(resp.status_code, code)
        self.assertEqual(list(self.files.iterdir()), [])

    async def test_idempotency_and_reuse_conflict(self):
        for i in range(2):
            resp = await self.client.post(SAVE, headers=KEY, files=[FILE],
                                          data={"diagnosisId": f"client-{i}"})
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp.json()["idempotent"], bool(i))
            self.assertEqual(resp.json()["diagnosisNo"], "client-0")
        resp = await self.client.post(SAVE, headers=KEY, data={"sheepId": "changed"}, files=[FILE])
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(len(list(self.files.iterdir())), 1)
        self.assertEqual(self.db.scalar(select(func.count(Record.id))), 1)

    async def test_file_content_must_match_even_at_same_size(self):
        await self.client.post(SAVE, headers=KEY, files=[FILE])
        changed = ("files", ("sample.jpg", b"diff", "image/jpeg"))
        conflict = await self.client.post(SAVE, headers=KEY, files=[changed])
        self.assertEqual(conflict.status_code, 409)
        self.assertEqual(len(list(self.files.iterdir())), 1)

    async def test_legacy_key_still_replays(self):
        # 旧版指纹顺序固定，不能由新实现反向构造预期值。
        raw = ("sheep_id=;reporter=;symptoms_text=;diagnosis=;treatment=;prevention=;"
               "symptoms=[];session_id=0;agent_mode=C;confidence=;file=sample.jpg:4;")
        self.db.add(Record(diagnosis_no="old", idempotency_key="test-key", created_by=1,
                           request_hash=hashlib.sha256(raw.encode()).hexdigest()))
        self.db.commit()
        resp = await self.client.post(SAVE, headers=KEY, files=[FILE])
        self.assertEqual(resp.json()["diagnosisNo"], "old")
        self.assertTrue(resp.json()["idempotent"])
        self.assertEqual(list(self.files.iterdir()), [])

    async def test_size_limit_is_checked_while_copying(self):
        # 无可靠大小元数据时，越界分块仍须被拒绝，不能留下部分写入的文件。
        file = UploadFile(BytesIO(b"12345"), filename="sample.jpg")
        with (
            patch.object(storage, "MAX_BYTES", 4),
            patch.object(storage, "CHUNK_BYTES", 2),
            self.assertRaises(ValidationFailed),
        ):
            storage.save_upload(file)
        self.assertEqual(list(self.files.iterdir()), [])

    async def test_owner_can_save_and_replay_without_duplication(self):
        self.user.role = "user"
        self.db.add(Consultation(session_no="S1", id=1, user_id=1))
        self.db.commit()
        for _ in range(2):
            resp = await self.client.post(SAVE, data={"sessionId": 1}, headers=KEY)
            self.assertEqual(resp.status_code, 200)
        self.assertEqual(self.db.scalars(select(Record.session_id)).all(), [1])
        resp = await self.client.post(SAVE, headers={"Idempotency-Key": "x" * 65})
        self.assertEqual(resp.status_code, 422)

    async def test_second_file_rejection_removes_first(self):
        resp = await self.client.post(SAVE, files=[FILE, ("files", ("bad.txt", b"test"))])
        self.assertEqual(resp.status_code, 422)
        self.assertEqual(list(self.files.iterdir()), [])
        self.assertEqual(self.db.scalar(select(func.count(Record.id))), 0)

    async def test_commit_failure_rolls_back_files_and_record(self):
        with (
            patch.object(self.db, "commit", side_effect=RuntimeError("synthetic failure")),
            self.assertLogs("app.error", level="ERROR"),
            self.assertRaisesRegex(RuntimeError, "synthetic failure"),
        ):
            await self.client.post(SAVE, files=[FILE])
        self.assertEqual(list(self.files.iterdir()), [])
        self.assertEqual(self.db.scalar(select(func.count(Record.id))), 0)

    async def test_unique_race_at_flush_replays_winner(self):
        winner = (await self.client.post(SAVE, headers=KEY, files=[FILE])).json()
        # 模拟预查刚结束就有另一事务提交；真正的唯一索引在 flush 时抛异常。
        original = catalog_repo.record_by_idempotency
        with patch.object(catalog_repo, "record_by_idempotency",
                          side_effect=[None, original(self.db, 1, "test-key")]):
            replay = await self.client.post(SAVE, headers=KEY, files=[FILE])
        self.assertEqual(replay.status_code, 200)
        self.assertTrue(replay.json()["idempotent"])
        self.assertEqual(replay.json()["id"], winner["id"])
        self.assertEqual(len(list(self.files.iterdir())), 1)
        self.assertEqual(self.db.scalar(select(func.count(Record.id))), 1)

    async def test_treatment_edit_api_contract(self):
        self.db.add(Record(id=1, diagnosis_no="R1"))
        self.db.add(Treatment(id=1, record_id=1, plan_content="initial"))
        self.db.commit()
        resp = await self.client.put("/v1/expert/treatment/update",
                                     json={"id": 1, "plan_content": "updated"})
        self.assertEqual(resp.status_code, 200)
        data = (await self.client.get("/v1/expert/detail/1")).json()
        self.assertEqual(data["treatments"][0]["planContent"], "updated")


if __name__ == "__main__":
    unittest.main()
