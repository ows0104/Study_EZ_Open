"""학번 등록·러너 토큰·자동 출제 스위치 명령과 init-db의 학번 준비(docs/changes/2026-12-07-cohort-spaces).

학번 표가 유일 색인 없이 먼저 서 있고 계정의 학번이 빈 DB에서 init-db를 두 번 돌린다."""

from __future__ import annotations

import contextlib
import io
import os
import tempfile
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="studyez-cohort-cli-"))
os.environ.update(ENVIRONMENT="local-test", DATABASE_URL=f"sqlite:///{(TMP / 'test.db').as_posix()}",
                  RUNNER_TOKEN="runner-token", STUDYEZ_LOCAL_STORAGE_DIR=str(TMP / "storage"))

from sqlalchemy import inspect, text  # noqa: E402
from sqlalchemy.exc import IntegrityError  # noqa: E402

from app import cli, cohorts  # noqa: E402
from app.database import SessionLocal, engine  # noqa: E402
from app.models import FIRST_COHORT, Cohort, Profile  # noqa: E402


def said(action, *args) -> str:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        action(*args)
    return out.getvalue()


def refused(action, *args) -> str:
    try:
        action(*args)
    except SystemExit as stop:
        return str(stop)
    raise AssertionError("거절해야 하는 명령이 통과했다")


def main() -> None:
    # 유일 색인이 붙기 전에 선 학번 표, 그리고 학번이 생기기 전부터 있던 계정(학번이 비어 있다).
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE cohort (id VARCHAR(16) PRIMARY KEY, label TEXT NOT NULL, "
                                "runner_token_hash VARCHAR(64), auto_main_quiz BOOLEAN NOT NULL, created_at DATETIME)"))
    Profile.__table__.create(engine)
    with SessionLocal() as db:
        db.add(Profile(id="old-user", email="old@example.com"))
        db.commit()
    first = said(cli.init_db)
    assert "유일 색인을 붙였습니다" in first and f"첫 학번 '{FIRST_COHORT}'을 세우고 계정 1개" in first, first
    again = said(cli.init_db)
    assert "유일 색인" not in again and "첫 학번" not in again, again  # 두 번째는 아무것도 안 바꾼다
    assert any(found.get("unique") and found["column_names"] == ["runner_token_hash"]
               for found in inspect(engine).get_indexes("cohort"))
    with SessionLocal() as db:
        assert db.get(Profile, "old-user").cohort == FIRST_COHORT
        assert db.get(Cohort, FIRST_COHORT).auto_main_quiz is True

    # 등록: 새 학번은 자동 Main-Quiz가 꺼진 채 선다.
    assert "꺼져 있습니다" in said(cli.cohort_add, "b2", "둘째 학번")
    assert "이미 있습니다" in refused(cli.cohort_add, "b2", "다시")
    assert "영문·숫자" in refused(cli.cohort_add, "b-2", "칸 id에 못 붙는 글자")
    assert "없습니다" in refused(cli.cohort_token, "nope")

    # 토큰: 값은 낼 때 한 번만 보이고 표에는 해시만 남는다. 다시 내면 앞의 것은 죽는다.
    token = said(cli.cohort_token, "b2").strip().splitlines()[-1]
    with SessionLocal() as db:
        stored = db.get(Cohort, "b2").runner_token_hash
        assert stored == cohorts.token_hash(token) and token not in stored
        assert cohorts.of_runner_token(db, token) == "b2"
        assert cohorts.of_runner_token(db, "") is None and cohorts.of_runner_token(db, "runner-token") is None
    newer = said(cli.cohort_token, "b2")
    assert "앞의 토큰은 이제 안 됩니다" in newer
    with SessionLocal() as db:
        assert cohorts.of_runner_token(db, token) is None
        assert cohorts.of_runner_token(db, newer.strip().splitlines()[-1]) == "b2"
        # 같은 토큰이 두 학번을 가리킬 수 없다.
        db.add(Cohort(id="c3", label="셋째", runner_token_hash=db.get(Cohort, "b2").runner_token_hash))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
        else:
            raise AssertionError("같은 토큰 해시가 두 학번에 들어갔다")

    # 자동 Main-Quiz 스위치와 목록.
    said(cli.cohort_auto, "b2", True)
    listing = said(cli.cohort_list)
    assert f"{FIRST_COHORT}\t" in listing and "b2\t둘째 학번\t계정 0\t러너 토큰 있음\t자동 Main-Quiz 켜짐" in listing, listing
    said(cli.cohort_auto, "b2", False)
    with SessionLocal() as db:
        assert not cohorts.auto_main_quiz(db, "b2") and cohorts.auto_main_quiz(db, FIRST_COHORT)
    print("PASS: init-db가 옛 DB에 학번을 세우고(두 번 돌려도 같다), 학번 등록·토큰·자동 출제 스위치가 선다")


if __name__ == "__main__":
    main()
