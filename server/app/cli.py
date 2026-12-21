"""운영용 잡일. 학기 초에 한 번씩, 그리고 파이프라인을 갈아엎을 때 한 번.

    python -m app.cli init-db                    표를 세우고 빠진 칼럼을 붙인다
    python -m app.cli seed-timetable             data/timetable/의 최신 학기 파일
    python -m app.cli seed-timetable <경로>       다른 것을 먹일 때
    python -m app.cli seed-timetable <경로> --cohort <학번>
                                                 그 학번의 시간표로 넣는다(없으면 첫 학번). 다른 학번은 경로가 꼭 있어야 한다
    python -m app.cli check-timetable <경로>      시간표 JSON을 읽어만 본다(DB는 안 건드린다). 새 학번 시간표를 넣기 전에
    python -m app.cli cohort-list                학번과 러너 토큰 유무·자동 Main-Quiz
    python -m app.cli cohort-add <학번> <이름>    학번을 등록한다(이름은 화면에 보이는 것)
    python -m app.cli cohort-token <학번>         그 학번의 러너 토큰을 새로 낸다. 값은 이때 한 번만 보인다
    python -m app.cli cohort-auto <학번> on|off   올해 필기가 처음 올라온 강의의 Main-Quiz 자동 요청
    python -m app.cli purge-artifacts            무엇이 지워질지만 본다
    python -m app.cli purge-artifacts --apply    정말 지운다
    python -m app.cli main-quiz-light            Main-Quiz 사본 칸·그림 표: 무엇을 만들고 채울지만 본다
    python -m app.cli main-quiz-light --apply    칸·표를 만들고 비어 있는 판을 채운다(원본은 그대로)
    python -m app.cli main-quiz-photo-sources <과목> <회차> [S1=<pdf> ...]
                                                 사진 반입 판의 참고 원본 사본: 무엇을 올릴지만 본다
    python -m app.cli main-quiz-photo-sources <과목> <회차> [S1=<pdf> ...] --apply
                                                 지문이 같은 PDF만 지문 이름 키로 올린다(DB는 읽기만)

마이그레이션 도구를 두지 않았다. 표가 열둘이고 고치는 사람이 한 명이라
Alembic이 얹는 무게가 그것으로 막는 사고보다 크다. 스키마가 바뀌면 여기서
다시 만든다.

**칼럼 하나가 느는 것은 그 「다시 만든다」로 못 한다.** `create_all`은 없는 표만
세우고 이미 서 있는 표는 손대지 않는다. 그래서 `ADDED_COLUMNS`에 한 줄로 적고
`init-db`가 지나며 붙인다.
"""

from __future__ import annotations

import json
import sys
import unicodedata
from datetime import date as Date
from pathlib import Path

from sqlalchemy import func, inspect, select, text, update

from app import cohorts
from app.database import Base, SessionLocal, engine
from app.matching import relink
from app.models import (
    APP_STUDYEZ,
    FIRST_COHORT,
    FIRST_COHORT_LABEL,
    ROLE_ADMIN,
    ROLE_MEMBER,
    AppGrant,
    Cohort,
    Lecture,
    Profile,
    TimetableEvent,
)
from app.naming import (
    course_from_title,
    nfc,
    normalize_stem,
    professor_names,
    slot_from_time,
    strip_lead_topic,
)
from app.storage import ObjectStorage, StorageNotConfigured

# 표가 선 뒤에 붙은 칼럼. **`create_all`은 없는 표는 세우지만 없는 칼럼은 안 붙인다** —
# 이미 서 있는 운영 DB는 여기를 지나야 새 칼럼을 갖는다. 이미 있으면 건너뛴다.
#
# 마이그레이션 도구를 두지 않은 사정은 이 파일 첫머리에 있다. 그 대신 **붙인 칼럼을
# 여기 한 줄로 남긴다** — 다음 사람이 운영 DB와 모델이 어디서 갈라졌는지 볼 자리다.
ADDED_COLUMNS = (
    # 2026-12-07 학번별 공간(docs/changes/2026-12-07-cohort-spaces). 이미 있던 줄은 전부 첫 학번이다.
    # profile만 기본값이 없다 — 새로 가입한 사람은 학번을 안 고른 상태(NULL)여야 하고,
    # 그 전부터 있던 계정은 `open_first_cohort`가 한 번 채운다.
    ("profile", "cohort", "VARCHAR(16)"),
    ("timetable_event", "cohort", f"VARCHAR(16) NOT NULL DEFAULT '{FIRST_COHORT}'"),
    ("lecture", "cohort", f"VARCHAR(16) NOT NULL DEFAULT '{FIRST_COHORT}'"),
    ("course_alias", "cohort", f"VARCHAR(16) NOT NULL DEFAULT '{FIRST_COHORT}'"),
    ("notice", "cohort", "VARCHAR(16)"),
    ("app_grant", "cohort", "VARCHAR(16)"),
    # 2026-11-12 Main-Quiz 저장 방식: 그림 뺀 사본. 채우기는 `main-quiz-light --apply`.
    ("root_content", "light", "JSON"),
    ("lecture", "preview_source", "JSON"),
    ("asset_grab", "request_stats", "JSON NOT NULL DEFAULT '{}'"),
    ("quiz_bank", "linked_at", "TIMESTAMP WITH TIME ZONE"),
    ("quiz_bank", "share_url", "TEXT NOT NULL DEFAULT ''"),
    ("profile", "review_prompt", "TEXT NOT NULL DEFAULT ''"),
    ("bank_feedback", "highlighted", "BOOLEAN NOT NULL DEFAULT TRUE"),
    ("bank_feedback", "correction", "JSON"),
    # 2026-11-17 Main-Quiz 개인 수정에서 문항 형식 바꾸기. NULL이면 원래 형식.
    ("bank_personal_edit", "structure", "JSON"),
    # 2026-10-04 예습 카드가 「왜 냈나」와 도전 문제 표시를 갖는다. 복습 표도 모양을 같이 쓴다.
    ("pre_item", "why_asked", "TEXT NOT NULL DEFAULT ''"),
    ("main_item", "why_asked", "TEXT NOT NULL DEFAULT ''"),
    ("pre_item", "challenge", "BOOLEAN NOT NULL DEFAULT FALSE"),
    ("main_item", "challenge", "BOOLEAN NOT NULL DEFAULT FALSE"),
    # 같은 날 「왜 냈나」를 유형별 배지로.
    ("pre_item", "why_tags", "JSON NOT NULL DEFAULT '[]'"),
    ("main_item", "why_tags", "JSON NOT NULL DEFAULT '[]'"),
    ("pre_item", "learning_support", "JSON NOT NULL DEFAULT '{}'"),
    ("main_item", "learning_support", "JSON NOT NULL DEFAULT '{}'"),
    # 2026-09-23 사이트에서 고친 빈칸 카드를 덱으로 되돌리려면 원문이 있어야 한다.
    ("pre_item", "source_stem", "TEXT NOT NULL DEFAULT ''"),
    ("main_item", "source_stem", "TEXT NOT NULL DEFAULT ''"),
    ("card_edit", "source_stem", "TEXT"),
    # 2026-08-25 개인 예습도 ChatGPT·Gemini·Claude 중 어디에서 만든 것인지 남긴다.
    ("user_preview", "provider", "VARCHAR(32) NOT NULL DEFAULT 'chatgpt'"),
    # 2026-08-24 복습 덱도 같은 우편함을 쓰게 되면서.
    ("prequiz_job", "kind", "VARCHAR(8) NOT NULL DEFAULT 'pre'"),
    # 2026-08-24 「다시 만들기」가 러너까지 가려면 이 값이 표에 남아야 한다.
    ("prequiz_job", "force", "BOOLEAN NOT NULL DEFAULT FALSE"),
    # 2026-09-01 재료가 도착하면 자동으로 세운다. 상한은 자동에만 건다.
    ("prequiz_job", "origin", "VARCHAR(8) NOT NULL DEFAULT 'button'"),
    # 2026-09-01 일꾼이 둘이 되면서 — 끊겼다 붙은 일꾼이 자기 편을 되찾는 값.
    ("prequiz_job", "worker", "VARCHAR(16) NOT NULL DEFAULT ''"),
    # 2026-09-01 「어디까지 왔나·얼마나 남았나」를 화면이 말하려면 표에 있어야 한다.
    ("prequiz_job", "stage_index", "INTEGER NOT NULL DEFAULT 0"),
    ("prequiz_job", "stage_total", "INTEGER NOT NULL DEFAULT 0"),
    ("prequiz_job", "eta_seconds", "INTEGER NOT NULL DEFAULT 0"),
    ("prequiz_job", "stage_started_at", "TIMESTAMP WITH TIME ZONE"),
    # 2026-12-17 가입 때 받는 이름. 비어 있으면 아직 안 적은 것이다(docs/changes/2026-12-17-signup-name).
    ("profile", "name", "VARCHAR(40) NOT NULL DEFAULT ''"),
    # 2026-09-02 모델 한도로 멈춘 편이 풀리는 시각까지 큐에 서 있다가 저절로 이어진다.
    ("prequiz_job", "resume_at", "TIMESTAMP WITH TIME ZONE"),
    # 2026-09-03 사람이 줄에서 옮긴 자리. 0이면 안 건드린 것이라 자동 순위가 정한다.
    ("prequiz_job", "queue_rank", "INTEGER NOT NULL DEFAULT 0"),
    # 2026-09-03 「멈추기」. 도는 편을 서버가 못 죽이므로 여기 적어 두고 러너가 받아 간다.
    ("prequiz_job", "cancel_requested", "BOOLEAN NOT NULL DEFAULT FALSE"),
    # 2026-09-24 러너가 만들기 전에 사람에게 전략을 묻는다. 묻는 말과 고른 답.
    ("prequiz_job", "ask", "TEXT NOT NULL DEFAULT ''"),
    ("prequiz_job", "strategy", "VARCHAR(16) NOT NULL DEFAULT ''"),
    # 2026-09-07 제보를 사진으로도 묶어 세려고. 표시용 `image`와 갈라 둔 값이다.
    ("spotter_report", "images", "TEXT NOT NULL DEFAULT ''"),
    # 2026-09-18 웹 풀이가 망각곡선으로 돈다. 일곱 칼럼이 카드 한 장의 일정이고
    # 값을 정하는 것은 `app/srs.py` 하나다. **두 갈래에 똑같이 붙는다** — 한쪽만
    # 붙이면 그 갈래는 매번 처음부터 익히게 된다.
    #
    # 기본값이 「아직 일정이 없다」다. 운영 DB에 이미 쌓인 줄은 그 상태로 읽히고,
    # 다음에 찍을 때 사다리의 첫 칸에 오른다.
    *(
        (table, column, ddl)
        for table in ("quiz_attempt", "main_attempt")
        for column, ddl in (
            ("state", "VARCHAR(10) NOT NULL DEFAULT 'new'"),
            ("step", "INTEGER NOT NULL DEFAULT 0"),
            ("interval_days", "INTEGER NOT NULL DEFAULT 0"),
            ("ease", "DOUBLE PRECISION NOT NULL DEFAULT 2.5"),
            ("reps", "INTEGER NOT NULL DEFAULT 0"),
            ("lapses", "INTEGER NOT NULL DEFAULT 0"),
            ("due_at", "TIMESTAMP WITH TIME ZONE"),
        )
    ),
)


def ensure_columns() -> None:
    inspector = inspect(engine)
    added = []
    with engine.begin() as connection:
        for table, column, ddl in ADDED_COLUMNS:
            if table not in inspector.get_table_names():
                continue
            if column in {row["name"] for row in inspector.get_columns(table)}:
                continue
            connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}"))
            added.append(f"{table}.{column}")
    if added:
        print(f"칼럼을 붙였습니다: {', '.join(added)}")


def backfill_app_grants() -> None:
    """`profile.is_approved` 불리언을 `app_grant` 줄로 옮긴다.

    **한 번만 하는 일이고, 여러 번 돌려도 같다.** 이미 줄이 있으면 건너뛴다.
    옛 칼럼을 지우지는 않는다 — 지웠다가 되돌릴 일이 생기면 값이 없어서
    못 되돌린다. 읽는 쪽은 이미 표를 보므로 남아 있어도 아무 일도 안 한다.
    """
    inspector = inspect(engine)
    columns = {row["name"] for row in inspector.get_columns("profile")}
    if "is_approved" not in columns:
        return  # 이미 칼럼을 뗀 DB. 옮길 것이 없다.

    with SessionLocal() as db:
        have = {
            (row.user_id, row.app)
            for row in db.scalars(select(AppGrant).where(AppGrant.app == APP_STUDYEZ)).all()
        }
        rows = db.execute(
            text("SELECT id, is_admin, is_approved FROM profile WHERE is_approved")
        ).all()
        made = 0
        for user_id, is_admin, _ in rows:
            if (user_id, APP_STUDYEZ) in have:
                continue
            db.add(
                AppGrant(
                    user_id=user_id,
                    app=APP_STUDYEZ,
                    role=ROLE_ADMIN if is_admin else ROLE_MEMBER,
                )
            )
            made += 1
        if made:
            db.commit()
            print(f"app_grant로 옮긴 승인: {made}건")


def ensure_course_alias_key() -> None:
    """`course_alias`의 키를 (cohort, course_key)로. 학번마다 같은 과목을 다른 폴더에 이을 수 있어야 한다.

    새로 세운 DB는 처음부터 그 키다. 이미 서 있던 표만 여기서 바꾼다. 여러 번 돌려도 같다.
    되돌리기: `ALTER TABLE course_alias DROP CONSTRAINT course_alias_pkey; ALTER TABLE course_alias ADD PRIMARY KEY (course_key);`
    SQLite는 키를 못 바꾼다. 로컬 옛 DB는 키가 그대로 남고, 학번이 하나인 동안은 차이가 없다."""
    inspector = inspect(engine)
    if "course_alias" not in inspector.get_table_names():
        return
    key = inspector.get_pk_constraint("course_alias")
    if key.get("constrained_columns") != ["course_key"]:
        return
    if engine.dialect.name != "postgresql":
        print("course_alias 키는 그대로 둡니다(이 DB는 키를 바꿀 수 없습니다. 새로 세우면 새 키입니다).")
        return
    with engine.begin() as connection:
        connection.execute(text(f'ALTER TABLE course_alias DROP CONSTRAINT "{key["name"]}"'))
        connection.execute(text("ALTER TABLE course_alias ADD PRIMARY KEY (cohort, course_key)"))
    print("course_alias 키를 (cohort, course_key)로 바꿨습니다.")


def ensure_cohort_token_index() -> None:
    """`cohort.runner_token_hash`는 유일해야 한다 — 토큰 하나가 두 학번을 가리키면 안 된다.

    새로 세운 표는 처음부터 유일하다. 그 칸이 유일해지기 전에 선 표만 여기서 색인을 붙인다. 여러 번 돌려도 같다."""
    inspector = inspect(engine)
    if "cohort" not in inspector.get_table_names():
        return
    unique = [found["column_names"] for found in inspector.get_unique_constraints("cohort")]
    unique += [found["column_names"] for found in inspector.get_indexes("cohort") if found.get("unique")]
    if ["runner_token_hash"] in unique:
        return
    with engine.begin() as connection:
        connection.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_cohort_runner_token_hash ON cohort (runner_token_hash)"))
    print("cohort.runner_token_hash에 유일 색인을 붙였습니다.")


def open_first_cohort() -> None:
    """첫 학번 한 줄을 세우고, 학번이 생기기 전부터 있던 계정을 거기에 넣는다. **한 번만 하는 일이다.**

    첫 학번 줄이 이미 있으면 아무것도 안 한다 — 그 뒤에 가입한 「학번 안 고른 사람」을 끌어넣지 않으려는 것이다."""
    with SessionLocal() as db:
        if db.get(Cohort, FIRST_COHORT) is not None:
            return
        # 자동 Main-Quiz 요청은 이 학번에 대한 결정이다(2026-11-24). 새 학번은 꺼진 채 시작한다.
        db.add(Cohort(id=FIRST_COHORT, label=FIRST_COHORT_LABEL, auto_main_quiz=True))
        moved = db.execute(update(Profile).where(Profile.cohort.is_(None)).values(cohort=FIRST_COHORT)).rowcount
        db.commit()
    print(f"첫 학번 '{FIRST_COHORT}'을 세우고 계정 {moved}개를 넣었습니다.")


def cohort_list() -> None:
    with SessionLocal() as db:
        rows = cohorts.listed(db)
        for row in rows:
            people = db.scalar(select(func.count()).select_from(Profile).where(Profile.cohort == row.id))
            # 첫 학번의 러너는 서버 환경 변수의 토큰을 쓴다. 「없음」이라고 적으면 러너가 못 붙는 것으로 읽힌다.
            token = "서버 설정" if row.id == FIRST_COHORT else ("있음" if row.runner_token_hash else "없음")
            print(f"{row.id}	{row.label}	계정 {people}	러너 토큰 {token}"
                  f"	자동 Main-Quiz {'켜짐' if row.auto_main_quiz else '꺼짐'}")
        if not rows:
            print("등록된 학번이 없습니다. init-db가 첫 학번을 세웁니다.")


def _cohort_change(change, *args):
    """학번을 고치는 일은 `app/cohorts.py`에 있다(관리 화면과 같은 함수). 거절은 명령의 종료 메시지로 낸다."""
    with SessionLocal() as db:
        try:
            result = change(db, *args)
        except cohorts.CohortError as error:
            raise SystemExit(str(error)) from error
        db.commit()
        return result


def cohort_add(cohort: str, label: str) -> None:
    _cohort_change(cohorts.register, cohort, label)
    print(f"학번 '{cohort}'({label})을 등록했습니다. 자동 Main-Quiz는 꺼져 있습니다.")


def cohort_token(cohort: str) -> None:
    """그 학번의 러너 토큰을 새로 낸다. 표에는 해시만 두므로 **값은 지금 한 번만 보인다.** 다시 내면 앞의 토큰은 죽는다."""
    token, replaced = _cohort_change(cohorts.issue_runner_token, cohort)
    print(f"학번 '{cohort}'의 러너 토큰{'을 바꿨습니다(앞의 토큰은 이제 안 됩니다)' if replaced else '을 냈습니다'}. 러너 프로필의 토큰 파일에 넣으세요:")
    print(token)


def cohort_auto(cohort: str, on: bool) -> None:
    _cohort_change(cohorts.set_auto_main_quiz, cohort, on)
    print(f"학번 '{cohort}'의 자동 Main-Quiz 요청을 {'켰습니다' if on else '껐습니다'}.")


def init_db() -> None:
    Base.metadata.create_all(engine)
    ensure_columns()
    ensure_course_alias_key()
    ensure_cohort_token_index()
    backfill_app_grants()
    open_first_cohort()
    print(f"{len(Base.metadata.tables)}개 표를 준비했습니다.")


# 학기 시간표가 사는 자리. `server/`는 따로 배포되지만 이 명령은 로컬에서만 돈다
# (운영 DB를 향해 사람이 손으로 부른다) — 저장소 안을 봐도 된다.
TIMETABLE_DIR = Path(__file__).resolve().parents[2] / "data" / "timetable"


def latest_timetable() -> Path:
    """경로를 안 주면 먹일 파일. **이름순 마지막이 최신 학기다**(`2026_본1_2학기_…`).

    2026-08-31까지 이 파일은 옛 파이프라인 저장소에 혼자 있었고, 그래서 부르는 자리마다
    절대경로를 손으로 적었다. 적는 자리가 많으면 하나는 낡은 사본을 가리키게 된다.
    """
    found = sorted(TIMETABLE_DIR.glob("*.json"))
    if not found:
        raise SystemExit(f"{TIMETABLE_DIR}에 시간표 JSON이 없습니다. 경로를 주세요.")
    return found[-1]


COHORT_ID = cohorts.COHORT_ID

# 화면과 매칭이 아는 칸 종류. 여기 없는 값은 캘린더에 「그 밖」으로만 그려지고 강의가 안 붙는다.
KNOWN_CATEGORIES = ("lecture", "practice", "exam", "holiday", "elective", "study")


def timetable_report(events: list) -> list[str]:
    """시간표 JSON을 `seed-timetable`이 읽는 눈으로 읽어 본 결과. DB를 건드리지 않는다.

    새 학번의 시간표는 요람을 사람이 옮겨 적은 것이라 모양이 흔들린다. 넣고 나서 캘린더로 찾는 대신
    넣기 전에 본다 — 과목이 어떻게 갈리는지(블럭 판정의 재료), 시험 칸, 못 읽는 칸, 겹치는 id.
    """
    names = professor_names([
        (str(raw.get("details", "")), str(raw.get("professor", ""))) for raw in events if isinstance(raw, dict)
    ])
    ids: dict[str, int] = {}
    days: list[str] = []
    kinds: dict[str, int] = {}
    courses: dict[str, dict] = {}
    unreadable, mended, off_hour, exams = [], [], 0, []
    for raw in events:
        if not isinstance(raw, dict):
            unreadable.append(str(raw)[:80])
            continue
        event_id = str(raw.get("id", "")).strip()
        day, start = str(raw.get("date", "")).strip(), str(raw.get("startTime", "")).strip()
        try:
            Date.fromisoformat(day)
        except ValueError:
            day = ""
        if not event_id or not day or not start:
            unreadable.append(json.dumps(raw, ensure_ascii=False)[:80])
            continue
        ids[event_id] = ids.get(event_id, 0) + 1
        days.append(day)
        kind = str(raw.get("category", "lecture")).strip() or "lecture"
        kinds[kind] = kinds.get(kind, 0) + 1
        title = nfc(str(raw.get("title", "")))
        details = unicodedata.normalize("NFC", str(raw.get("details", "")))
        given = nfc(str(raw.get("professor", "")))
        if strip_lead_topic(details, given, names) != given:
            mended.append(f"{day} {start} {title}")
        off_hour += slot_from_time(start) is None
        if kind == "exam":
            exams.append(f"{day} {title}")
        if kind in ("lecture", "practice"):
            course = nfc(str(raw.get("course", "")).strip()) or course_from_title(title)
            found = courses.setdefault(course, {"count": 0, "first": day, "last": day})
            found["count"] += 1
            found["first"], found["last"] = min(found["first"], day), max(found["last"], day)

    lines = [f"칸 {len(days)}개" + (f" · {min(days)} ~ {max(days)}" if days else "")]
    lines.append("종류: " + ", ".join(f"{kind} {count}" for kind, count in sorted(kinds.items(), key=lambda item: -item[1])))
    strange = sorted(kind for kind in kinds if kind not in KNOWN_CATEGORIES)
    if strange:
        lines.append(f"⚠ 모르는 종류 {strange} — 캘린더에 「그 밖」으로만 그려지고 강의가 안 붙는다. 아는 종류: {', '.join(KNOWN_CATEGORIES)}")
    lines.append(f"과목(강의·실습 칸의 제목에서 회차를 뗀 것) {len(courses)}개 — 러너는 이 이름으로 블럭을 가르고 자료 폴더와 잇는다:")
    for course, found in sorted(courses.items(), key=lambda item: item[1]["first"]):
        lines.append(f"  {found['first']} ~ {found['last']}  {found['count']:>3}칸  {course}")
    lone = [course for course, found in courses.items() if found["count"] == 1]
    if lone:
        lines.append(f"⚠ 한 칸뿐인 과목 {len(lone)}개 — 제목이 회차 없이 강의 이름이면 칸마다 다른 과목이 된다. "
                     "그런 블럭은 칸에 `course`를 적는다(data/timetable/README.md).")
    lines.append(f"시험 칸 {len(exams)}개" + (":" if exams else " — ⚠ 시험이 없으면 D-day와 학습 계획이 안 선다."))
    lines += [f"  {line}" for line in exams]
    if off_hour:
        lines.append(f"정각에 시작하지 않는 칸 {off_hour}개 — 교시가 비지만 캘린더에는 시각으로 그려진다.")
    doubled = sorted(event_id for event_id, count in ids.items() if count > 1)
    if doubled:
        lines.append(f"⚠ 겹치는 id {len(doubled)}개 — 뒤의 칸이 앞의 칸을 덮어쓴다: {', '.join(doubled[:8])}")
    if mended:
        lines.append(f"담당 칸에서 소제목을 뗄 칸 {len(mended)}개(요람과 대조할 것):")
        lines += [f"  {line}" for line in mended]
    if unreadable:
        lines.append(f"⚠ 읽지 못하는 칸 {len(unreadable)}개(id·date·startTime 중 빠졌거나 날짜가 YYYY-MM-DD가 아니다):")
        lines += [f"  {line}" for line in unreadable[:20]]
    return lines


def check_timetable(path: Path) -> None:
    events = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(events, list):
        raise SystemExit("시간표 JSON은 배열이어야 합니다.")
    print(f"{path.name} — 읽어만 봤습니다(DB는 그대로).")
    for line in timetable_report(events):
        print(line)


def seed_timetable(path: Path, cohort: str = FIRST_COHORT) -> None:
    """시간표 JSON → 그 학번의 `timetable_event`.

    캘린더가 이것만으로 그려진다. 파이프라인 산출물은 나중에 점으로 붙는다.

    **세션을 그 학번 안에 둔다.** 아래의 「파일에 없는 칸 지우기」와 「강의 다시 붙이기」가
    다른 학번의 칸과 강의를 건드리지 않는 것은 그 덕이다.
    """
    events = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(events, list):
        raise SystemExit("시간표 JSON은 배열이어야 합니다.")

    # 담당 칸 앞에 소제목이 끌려 들어온 칸을 되돌린다. 이름 사전이 시간표 전체에서
    # 나오므로 한 칸씩 볼 수 없고 여기서 먼저 모은다(`naming.strip_lead_topic`).
    names = professor_names([
        (str(raw.get("details", "")), str(raw.get("professor", ""))) for raw in events
    ])

    with SessionLocal() as db:
        # 첫 학번은 줄이 없어도 받는다(학번이 생기기 전의 DB·검사). 오타 난 학번으로 칸이 쌓이는 것만 막는다.
        if cohort != FIRST_COHORT and db.get(Cohort, cohort) is None:
            raise SystemExit(f"없는 학번입니다: {cohort}. 먼저 학번을 등록하세요.")
        if not COHORT_ID.fullmatch(cohort):
            raise SystemExit(f"학번 키는 영문·숫자 1~16자입니다: {cohort}")
        cohorts.enter(db, cohort)
        seen: set[str] = set()
        skipped: list[str] = []
        mended: list[str] = []
        for raw in events:
            event_id = str(raw.get("id", "")).strip()
            date_text = str(raw.get("date", "")).strip()
            start_time = str(raw.get("startTime", "")).strip()
            if not event_id or not date_text or not start_time:
                skipped.append(json.dumps(raw, ensure_ascii=False)[:80])
                continue
            # 칸 id는 표 전체에서 하나다. 같은 날 같은 휴일 칸은 학번끼리 같은 id가 되므로
            # 첫 학번 밖의 칸에는 학번을 붙인다. 첫 학번의 id는 예전 그대로다.
            # 잇는 글자는 「-」다 — 족보 경로가 칸 id를 [A-Za-z0-9_-]로만 받는다(routes/jokbo.py).
            if cohort != FIRST_COHORT:
                event_id = f"{cohort}-{event_id}"
            seen.add(event_id)

            event = db.get(TimetableEvent, event_id)
            if event is None:
                event = TimetableEvent(id=event_id, cohort=cohort)
                db.add(event)
            event.date = Date.fromisoformat(date_text)
            event.start_time = start_time
            event.end_time = str(raw.get("endTime", "")).strip()
            # 시간표 JSON도 NFD가 섞일 수 있다. 여기서 모아 두지 않으면 과목
            # 이름이 두 갈래로 갈라져 매칭이 통째로 빗나간다.
            event.title = nfc(str(raw.get("title", "")))
            event.details = unicodedata.normalize("NFC", str(raw.get("details", "")))
            given = nfc(str(raw.get("professor", "")))
            event.professor = strip_lead_topic(event.details, given, names)
            if event.professor != given:
                mended.append(f"{date_text} {start_time} {event.title}: {given} → {event.professor}")
            event.category = str(raw.get("category", "lecture")).strip() or "lecture"
            # 칸 제목이 강의 이름뿐인 블럭(생식·성장·발달 1, 2026-11-29)은 원본에 과목을
            # 직접 적는다. 안 적은 칸은 예전처럼 제목에서 회차를 뗀 것이다.
            event.course = nfc(str(raw.get("course", "")).strip()) or course_from_title(event.title)
            event.course_key = normalize_stem(event.course)
            event.slot = slot_from_time(start_time)

        stale = [
            event
            for event in db.scalars(select(TimetableEvent))
            if event.id not in seen
        ]
        for event in stale:
            db.delete(event)
        db.flush()

        # 시간표가 바뀌면 붙어 있던 강의의 자리도 바뀐다. 관리자가 확인한
        # 연결은 건드리지 않는다.
        relinked = 0
        for lecture in db.scalars(select(Lecture)):
            before = lecture.timetable_event_id
            relink(db, lecture)
            relinked += lecture.timetable_event_id != before
        db.commit()

    print(f"시간표 {len(seen)}칸을 넣었습니다. 지운 칸 {len(stale)}, 다시 붙인 강의 {relinked}.")
    if mended:
        # 손댄 자리는 전부 찍는다. 규칙이 오탐을 내면 여기서만 보인다 — 화면에서는
        # 「제목이 있는 칸」과 구별되지 않는다.
        print(f"담당 칸에서 소제목을 뗀 칸 {len(mended)}개:")
        for line in mended:
            print(f"  {line}")
    if skipped:
        # 읽지 못한 줄은 반드시 이유와 함께 보고한다. 조용히 넘어가면 캘린더에
        # 구멍이 뚫린 것을 아무도 모른다.
        print(f"읽지 못한 칸 {len(skipped)}개 (id·date·startTime 중 빠진 것이 있습니다):")
        for line in skipped:
            print(f"  {line}")


# 파이프라인이 만든 것. **강의록 PDF는 여기 없다** — 그건 제3자 저작물이고
# 파이프라인과 무관하게 학생에게 필요하다. 지우면 사이트가 빈 채로 남는다.
ARTIFACT_KINDS = ("main_apkg", "pre_apkg", "media")


# 컬럼 모양이 통째로 바뀐 표. 지운 뒤 새 스키마로 다시 세운다.
RESHAPED_TABLES = ("quiz_attempt", "pre_item")


def purge_artifacts(apply: bool = False) -> None:
    """파이프라인이 만든 것을 서버에서 내린다. 덱·문항·풀이 기록·근거 슬라이드.

    **되돌릴 수 없다.** 학생이 보던 자료가 사라지므로 기본은 세어 보여 주기만 하고,
    정말 지우려면 `--apply`를 준다.

    남기는 것:

        강의·시간표      캘린더가 이것으로 그려진다
        강의록 PDF       제3자 저작물이고 파이프라인과 무관하다
        예습 링크        사람이 만든 대화다. 덱과 함께 지울 이유가 없다
        계정·승인        말할 것도 없다

    **ORM을 쓰지 않고 SQL을 직접 쓴다.** 이 명령이 도는 시점의 DB는 아직 옛
    스키마이고 모델은 이미 새 모양이라, 매핑을 태우면 `pre_item.card_type이 없다`로
    죽는다. 지우는 일이 스키마를 아는 것보다 앞선다.
    """
    kinds = ", ".join(f"'{kind}'" for kind in ARTIFACT_KINDS)
    with SessionLocal() as db:
        rows = db.execute(text(
            f"SELECT kind, count(*), coalesce(sum(size_bytes), 0), "
            f"count(distinct subject || '/' || run_id) "
            f"FROM asset WHERE kind IN ({kinds}) GROUP BY kind")).all()
        counts = {name: int(db.execute(text(f"SELECT count(*) FROM {name}")).scalar() or 0)
                  for name in ("run_meta", "pre_item", "quiz_attempt")}
        assets = db.execute(text(
            f"SELECT object_key FROM asset WHERE kind IN ({kinds})")).scalars().all()

        print("지울 것:")
        total_bytes = 0
        for kind, count, size, lectures in rows:
            total_bytes += int(size or 0)
            print(f"  R2 {kind:<11} {count:>5}개 · {int(size or 0) / 1024 / 1024:>8.1f}MB · 강의 {lectures}편")
        for name, count in counts.items():
            print(f"  {name:<14} {count:>5}행")
        print(f"  합계           {len(assets)}개 파일 · {total_bytes / 1024 / 1024:.1f}MB")
        print("남기는 것: 강의 · 시간표 · 강의록 PDF · 예습 링크 · 계정")

        if not apply:
            print("--apply 를 주면 정말 지웁니다.")
            return

        removed, failed = 0, []
        try:
            storage = ObjectStorage()
        except StorageNotConfigured:
            storage = None
            print("⚠ R2 설정이 없다 — DB만 지우고 버킷의 파일은 남는다")
        if storage is not None:
            for key in assets:
                try:
                    storage.delete(key)
                    removed += 1
                except Exception as cause:                      # noqa: BLE001
                    # 한 파일이 안 지워졌다고 멈추지 않는다. 대신 **전부 적는다** —
                    # 조용히 넘기면 버킷에 남은 것을 아무도 모른다.
                    failed.append(f"{key}: {type(cause).__name__}")

        # 새 모양으로 다시 세운다. 컬럼이 바뀐 표라 비우는 것만으로는 안 된다.
        for table in RESHAPED_TABLES:
            db.execute(text(f"DROP TABLE IF EXISTS {table}"))
        db.execute(text("DELETE FROM run_meta"))
        db.execute(text(f"DELETE FROM asset WHERE kind IN ({kinds})"))
        db.commit()

    Base.metadata.create_all(engine)
    ensure_columns()
    print(f"R2에서 {removed}개를 지웠습니다. "
          f"DB 행 {sum(counts.values())}개를 지우고 {len(RESHAPED_TABLES)}개 표를 새 모양으로 세웠습니다.")
    if failed:
        print(f"버킷에서 못 지운 것 {len(failed)}개:")
        for line in failed[:20]:
            print(f"  {line}")


def main_quiz_light(apply: bool) -> None:
    """Main-Quiz 저장 방식(2026-11-12): `root_image` 표·`root_content.light` 칸을 만들고, 칸이 빈 판을 채운다.

    이 둘만 만든다(init-db처럼 다른 표·칼럼을 건드리지 않는다). 판마다 한 트랜잭션 — 중간에 멈춰도 다시 부르면
    남은 판만 채운다. 원본 `document`·digest·검토 표시·학습 기록은 읽기만 한다. 원본은 한 번에 하나만 메모리에 둔다."""
    from sqlalchemy import update
    from app.models.root_learning import RootContent, RootImage
    from app.root_learning import light

    inspector = inspect(engine)
    has_table = "root_image" in inspector.get_table_names()
    has_column = "light" in {c["name"] for c in inspector.get_columns("root_content")}
    print(f"root_image 표: {'있음' if has_table else '없음 → 만든다'} · root_content.light 칸: {'있음' if has_column else '없음 → 붙인다'}")
    table = RootContent.__table__
    with engine.connect() as connection:
        query = select(table.c.subject, table.c.run_id, table.c.revision, table.c.reviewed)
        if has_column:
            query = query.where(table.c.light.is_(None))
        keys = connection.execute(query.order_by(table.c.subject, table.c.run_id, table.c.created_at)).all()
    print(f"채울 판 {len(keys)}개 (검토된 판 {sum(1 for k in keys if k.reviewed)}개)")
    if not apply:
        print("바꾼 것 없음. 실제로 하려면 --apply")
        return
    RootImage.__table__.create(engine, checkfirst=True)
    if not has_column:
        with engine.begin() as connection:
            connection.execute(text("ALTER TABLE root_content ADD COLUMN light JSON"))
    images = filled = 0
    for subject, run_id, revision, _ in keys:
        key = (table.c.subject == subject) & (table.c.run_id == run_id) & (table.c.revision == revision)
        with engine.begin() as connection:
            document = connection.execute(select(table.c.document).where(key)).scalar_one()
            value = light.stored(document)
            added = light.save_images(connection, light.images_of(document))
            done = connection.execute(update(table).where(key & table.c.light.is_(None)).values(light=value)).rowcount
            del document
        images += added
        filled += done
        print(f"  {subject}/{run_id} {revision[:12]} 그림 +{added}{'' if done else ' (이미 채워짐)'}")
    print(f"채운 판 {filled}개, 새 그림 {images}개")


def main_quiz_photo_sources(subject: str, run_id: str, files: dict[str, Path], apply: bool) -> None:
    """사진 반입 판(photo-import/1)의 참고 원본(2026-11-15 photo-quiz-slides). 이 판에는 출제 기록이 없어 원본 PDF 사본이 없다.

    판의 각 원본(review.sources)에 대해 지문 이름 키(`evidence.photo_snapshot_key`)에 사본이 있는지 보고, 없으면
    ① 같은 과목의 출제 기록에 고정된 같은 지문 사본, ② 명령줄로 준 로컬 PDF 중 지문이 같은 것을 올린다.
    지문이 다르면 올리지 않는다. 판·학습 기록·DB는 읽기만 하고, 이미 있는 키는 덮어쓰지 않는다."""
    import hashlib
    import io as _io
    from sqlalchemy.orm import defer
    from app.models.root_generation import RootGeneration
    from app.models.root_learning import RootContent, RootControl
    from app.root_learning.evidence import photo_snapshot_key
    from app.root_learning.reviewed_import import source_records
    from app.storage import ObjectStorage
    from studyez_contracts.roots.media import photo_import

    storage = ObjectStorage()
    with SessionLocal() as db:
        control = db.get(RootControl, (subject, run_id))
        if control is None or not control.revision:
            raise SystemExit(f"{subject}/{run_id}: 활성 Main-Quiz 판이 없습니다.")
        revision = control.revision
        row = db.scalars(select(RootContent).where(RootContent.subject == subject, RootContent.run_id == run_id,
                                                   RootContent.revision == revision)).first()
        document = row.document if row else None
        if not document or not photo_import(document):
            raise SystemExit(f"{subject}/{run_id} {revision}: 사진 반입 판(photo-import/1)이 아닙니다.")
        frozen = {}
        for generation in db.scalars(select(RootGeneration).where(RootGeneration.subject == subject)
                                     .options(defer(RootGeneration.result), defer(RootGeneration.web_response))):
            try:
                records = source_records(generation)
            except Exception:  # noqa: BLE001 — 고정 사본이 맞지 않는 기록은 쓰지 않는다
                continue
            for record in records:
                if record.get('snapshotKey'):
                    frozen.setdefault(record['sha256'], record['snapshotKey'])
        db.rollback()
    print(f"{subject}/{run_id} {revision}")
    missing = 0
    for source in document['review']['sources']:
        sid, sha, key = source['source_id'], source['sha256'], photo_snapshot_key(source['sha256'])
        if storage.head(key) is not None:
            print(f"  {sid} 있음 {key}")
            continue
        body, origin = None, None
        if sha in frozen:
            body, origin = storage.get_bytes(frozen[sha]), f"고정 사본 {frozen[sha]}"
        if (body is None or hashlib.sha256(body).hexdigest() != sha) and sid in files:
            body, origin = files[sid].read_bytes(), f"로컬 {files[sid]}"
        if body is None or hashlib.sha256(body).hexdigest() != sha or not body.startswith(b'%PDF'):
            missing += 1
            print(f"  {sid} 없음 — 지문 {sha[:12]}인 PDF를 {sid}=<경로>로 주세요 ({source['label']})")
            continue
        if not apply:
            print(f"  {sid} 올릴 것 {len(body) / 1e6:.1f} MB ← {origin}")
            continue
        storage.upload_fileobj(_io.BytesIO(body), key, content_type='application/pdf')
        print(f"  {sid} 올림 {len(body) / 1e6:.1f} MB ← {origin}")
    if not apply:
        print("바꾼 것 없음. 실제로 하려면 --apply")
    if missing:
        raise SystemExit(1)


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    command = sys.argv[1]
    if command == "init-db":
        init_db()
    elif command == "seed-timetable":
        rest = sys.argv[2:]
        cohort = FIRST_COHORT
        if "--cohort" in rest:
            at = rest.index("--cohort")
            if at + 1 >= len(rest):
                raise SystemExit("--cohort 뒤에 학번을 주세요.")
            cohort = rest[at + 1]
            del rest[at:at + 2]
        if not rest and cohort != FIRST_COHORT:
            # 경로를 안 주면 data/timetable/의 최신 파일 = 첫 학번의 시간표다. 그것이 다른 학번에 들어가면 안 된다.
            raise SystemExit(f"학번 '{cohort}'의 시간표 파일 경로를 주세요. 경로 없이 넣는 것은 첫 학번뿐입니다.")
        seed_timetable(Path(rest[0]) if rest else latest_timetable(), cohort)
    elif command == "check-timetable" and len(sys.argv) == 3:
        check_timetable(Path(sys.argv[2]))
    elif command == "cohort-list":
        cohort_list()
    elif command == "cohort-add" and len(sys.argv) == 4:
        cohort_add(sys.argv[2], sys.argv[3])
    elif command == "cohort-token" and len(sys.argv) == 3:
        cohort_token(sys.argv[2])
    elif command == "cohort-auto" and len(sys.argv) == 4 and sys.argv[3] in ("on", "off"):
        cohort_auto(sys.argv[2], sys.argv[3] == "on")
    elif command == "purge-artifacts":
        purge_artifacts(apply="--apply" in sys.argv[2:])
    elif command == "main-quiz-light":
        main_quiz_light(apply="--apply" in sys.argv[2:])
    elif command == "main-quiz-photo-sources" and len(sys.argv) >= 4:
        files = dict(arg.split("=", 1) for arg in sys.argv[4:] if "=" in arg)
        main_quiz_photo_sources(sys.argv[2], sys.argv[3], {k: Path(v) for k, v in files.items()},
                                apply="--apply" in sys.argv[4:])
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
