"""로컬 시험 모드의 고정 계정이 학번을 오간다(docs/cohorts.md 「로컬에서 먼저 열어 보기」).

Supabase 없이 두 학번을 화면으로 눌러 보려면 고정 계정도 학번을 바꿀 수 있어야 한다.
계정 줄이 없는 동안은 예전과 같이 첫 학번이다."""

from __future__ import annotations

import os
import tempfile
from datetime import date
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="studyez-cohort-local-"))
os.environ.update(ENVIRONMENT="local-test", DATABASE_URL=f"sqlite:///{(TMP / 'test.db').as_posix()}",
                  RUNNER_TOKEN="runner-token", STUDYEZ_LOCAL_STORAGE_DIR=str(TMP / "storage"))

from fastapi.testclient import TestClient  # noqa: E402

from app import cli, cohorts  # noqa: E402
from app.auth import LOCAL_TEST_USER_ID  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models import FIRST_COHORT, Lecture, Profile  # noqa: E402

ME = {"Authorization": "Bearer local-test-token"}


def main() -> None:
    cli.init_db()
    with SessionLocal() as db:
        cohorts.register(db, "b2", "둘째 학번")
        for subject, cohort in (("첫과목", FIRST_COHORT), ("둘째과목", "b2")):
            db.add(Lecture(subject=subject, run_id="260101_01", cohort=cohort, uid=f"u-{cohort}", date=date(2026, 1, 1),
                           slot=1, slot_end=1, start_time="09:00", title=f"{subject} 강의", professors=[]))
        db.commit()

    with TestClient(app) as client:
        def sees(subject: str) -> int:
            return client.get(f"/api/lectures/{subject}/260101_01", headers=ME).status_code

        # 계정 줄이 없으면 예전 그대로 첫 학번이다.
        me = client.get("/api/me", headers=ME).json()
        assert me["cohort"]["id"] == FIRST_COHORT and me["isAdmin"] and me["multiCohort"], me
        assert (sees("첫과목"), sees("둘째과목")) == (200, 404)
        with SessionLocal() as db:
            assert db.get(Profile, LOCAL_TEST_USER_ID) is None

        # 없는 학번으로는 못 옮기고 계정 줄도 안 생긴다.
        assert client.put("/api/me/cohort", headers=ME, json={"cohort": "nope"}).status_code == 404
        with SessionLocal() as db:
            assert db.get(Profile, LOCAL_TEST_USER_ID) is None

        # 옮기면 계정 줄이 서고, 다음 요청부터 그 학번의 것만 보인다.
        moved = client.put("/api/me/cohort", headers=ME, json={"cohort": "b2"})
        assert moved.status_code == 200 and moved.json()["cohort"]["id"] == "b2", moved.text
        assert client.get("/api/me", headers=ME).json()["cohort"] == {"id": "b2", "label": "둘째 학번"}
        assert (sees("첫과목"), sees("둘째과목")) == (404, 200)

        # 돌아오면 다시 첫 학번이다.
        assert client.put("/api/me/cohort", headers=ME, json={"cohort": FIRST_COHORT}).status_code == 200
        assert (sees("첫과목"), sees("둘째과목")) == (200, 404)

    print("PASS: 로컬 시험 계정은 계정 줄이 없으면 첫 학번이고, 학번을 바꾸면 그 학번만 본다")


if __name__ == "__main__":
    main()
