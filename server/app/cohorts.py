"""학번별 공간. **다른 학번의 것은 없는 줄과 같다.**

설계: docs/changes/2026-12-07-cohort-spaces. 학번 열을 가진 표는 넷뿐이다
(`lecture`·`timetable_event`·`course_alias`·`notice`). 나머지는 강의 키나 시간표 칸을 거쳐 판정한다.

## 어떻게 거르나

요청의 세션에 학번을 실어 두면(`enter`), 그 세션이 내는 ORM 조회·수정·삭제에 조건이 저절로 붙는다.

    lecture · timetable_event · course_alias    cohort = 이 학번
    notice                                      cohort = 이 학번 또는 NULL(전체 공지)
    (subject, run_id)를 가진 표 전부             그 강의가 이 학번의 것
    event_id를 가진 표(족보 기록)                그 칸이 이 학번의 것

「이 학번의 것」은 학번에 따라 다르게 판정한다(`inherits`).

    첫 학번      다른 학번의 강의·칸이 **아닌** 것 전부. 강의 줄이 없는 옛 기록도 본다.
    그 밖의 학번  자기 강의·칸인 것만. 강의 키가 빈 줄(계정 단위 설정)은 본다.

첫 학번이 주인 없는 줄을 물려받는 까닭: 학번이 생기기 전의 것은 전부 첫 학번의 것이다.
강의 키 표의 절반은 `lecture`에 외래키가 없어(학습 기록·보관본) 강의 줄 없이 남은 줄이 있을 수 있고,
시간표를 다시 넣으면 사라진 칸의 족보 기록도 그렇다. 「자기 강의인 것만」으로 거르면 그 줄들이 첫 학번에서 사라진다.
학번이 하나뿐인 동안 첫 학번의 조건은 아무 줄도 빼지 않는다 — 배포 전후가 같다.

경로마다 `where`를 다는 대신 이렇게 한 까닭: 조회 자리가 수백 곳이고, 한 곳을 빠뜨리면 그대로 샌다.
새 표가 (subject, run_id)나 event_id를 가지면 목록에 저절로 든다(`_keyed`).
본인이 학번을 바꿀 수 있으므로 「내 기록」 조회도 걸러야 한다 — 옮기기 전 학번의 기록이 사람을 따라온다.

## 안 걸리는 것

- 학번을 싣지 않은 세션(명령줄, 서버 시작 때의 미리 만들기). 전부 본다.
- `text()`로 쓴 SQL과 `Model.__table__`을 직접 읽는 Core 문장. 요청 경로에서는 쓰지 않는다.
- INSERT. 다른 학번 강의에 줄을 새로 쓰는 것은 경로 검사(`guard_path`)와, 쓰기 전에 그 강의를 읽는 코드가 막는다.
- 칸 id·강의 키로 저장소를 바로 읽는 것(족보 문서). `events_shown`·`guard_path`로 먼저 묻는다.
- 프로세스 안 캐시. 캐시를 읽기 전에 그 강의가 보이는지 DB로 확인해야 한다(`lecture_shown`).

빠뜨린 자리는 `tests/test_cohort_isolation.py`가 읽기 경로 전부를 돌며 잡는다.
"""

from __future__ import annotations

import hashlib
import re
import secrets
from functools import lru_cache
from typing import Any

from fastapi import HTTPException, Request
from sqlalchemy import event, or_, select, tuple_
from sqlalchemy.orm import Session, with_loader_criteria
from sqlalchemy.sql.util import find_tables

from app.database import Base
from app.models import FIRST_COHORT, Cohort, CourseAlias, Lecture, Notice, Profile, TimetableEvent
from app.naming import nfc

KEY = "cohort"
# 학번을 안 고른 사람. 어떤 줄과도 안 맞는 값이라 아무것도 안 보인다.
NOBODY = ""
# 이 문장만 학번을 가리지 않는다: `db.execute(stmt, execution_options=EVERY_COHORT)`.
EVERY_COHORT = {"every_cohort": True}


def enter(db: Session, cohort: str | None) -> None:
    """이 세션이 이제부터 그 학번의 것만 본다. None은 「아무 학번도 아니다」이지 「전부」가 아니다."""
    db.info[KEY] = cohort or NOBODY


def current(db: Session) -> str | None:
    """세션에 실린 학번. 안 실렸으면(명령줄 등) None."""
    return db.info.get(KEY)


def inherits(cohort: str | None) -> bool:
    """주인 없는 줄(강의 줄이 없는 옛 기록, 사라진 칸의 기록)을 보는 쪽인가. 첫 학번과, 학번을 안 실은 세션."""
    return cohort is None or cohort == FIRST_COHORT


def _keyed() -> tuple[list[type], list[type]]:
    """강의 키를 가진 표와 시간표 칸을 가진 표. 모델에서 뽑으므로 새 표가 저절로 든다."""
    by_lecture, by_event = [], []
    for mapper in Base.registry.mappers:
        cls, columns = mapper.class_, set(mapper.columns.keys())
        if cls in (Lecture, TimetableEvent):
            continue
        if {"subject", "run_id"} <= columns:
            by_lecture.append(cls)
        elif "event_id" in columns:
            by_event.append(cls)
    return by_lecture, by_event


def token_hash(token: str) -> str:
    """러너 토큰을 표에 두는 모양. 값 자체는 어디에도 두지 않는다."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def of_runner_token(db: Session, token: str) -> str | None:
    """이 러너 토큰이 어느 학번의 것인가. 어느 학번 것도 아니면 None.

    환경 변수의 토큰(첫 학번)은 여기 오기 전에 `require_runner`가 먼저 본다."""
    if not token:
        return None
    return db.scalar(select(Cohort.id).where(Cohort.runner_token_hash == token_hash(token)))


def auto_main_quiz(db: Session, cohort: str | None) -> bool:
    """이 학번은 올해 필기가 처음 올라온 강의에 Main-Quiz를 자동으로 요청하는가.

    강의 자료가 외부 모델로 나가고 학생에게 공개되는 일이라 학번마다 따로 켠다(2026-12-07 결정: 새 학번은 꺼진 채 시작).
    학번 줄이 아직 없는 DB(학번이 생기기 전, 검사)에서는 첫 학번만 켜져 있다 — 2026-11-24부터의 동작 그대로다."""
    row = db.get(Cohort, cohort) if cohort else None
    if row is None:
        return cohort == FIRST_COHORT
    return bool(row.auto_main_quiz)


def people(cohort: str | None, *, platform: bool):
    """관리 화면에 보일 계정의 조건. 계정 표는 강의 키가 없어 세션 조건이 안 걸린다 — 사람을 읽는 자리가 직접 건다.

    운영자는 자기 학번 사람만 본다. 플랫폼 관리자는 거기에 더해 학번을 아직 안 고른 사람도 본다
    (그 사람을 들여 줄 사람이 달리 없다). 다른 학번 사람은 플랫폼 관리자도 자기 학번을 바꿔서 본다."""
    own = Profile.cohort == (cohort or NOBODY)
    return or_(own, Profile.cohort.is_(None)) if platform else own


def person(db: Session, user_id: str, cohort: str | None, *, platform: bool) -> Profile | None:
    """이 관리자가 다룰 수 있는 계정이면 그 줄, 아니면 None(없는 계정과 같게 답한다)."""
    return db.scalars(select(Profile).where(Profile.id == user_id, people(cohort, platform=platform))).first()


# 학번 키는 시간표 칸 id와 저장소 키 앞에 붙는다. 그래서 영문·숫자뿐이다.
COHORT_ID = re.compile(r"[A-Za-z0-9]{1,16}")


class CohortError(ValueError):
    """학번을 등록·수정할 수 없다. 메시지는 사람에게 그대로 보인다."""


def listed(db: Session) -> list[Cohort]:
    return list(db.scalars(select(Cohort).order_by(Cohort.created_at, Cohort.id)))


def _row(db: Session, cohort: str) -> Cohort:
    row = db.get(Cohort, cohort)
    if row is None:
        raise CohortError(f"학번 '{cohort}'이 없습니다. 먼저 등록하세요.")
    return row


def register(db: Session, cohort: str, label: str) -> Cohort:
    """학번 한 줄. 자동 Main-Quiz는 꺼진 채 시작한다. 시간표·러너 토큰·운영자는 따로 넣는다. commit은 부르는 쪽이 한다."""
    if not COHORT_ID.fullmatch(cohort):
        raise CohortError("학번은 영문·숫자 16자까지입니다(시간표 칸 id 앞에 붙는다).")
    if db.get(Cohort, cohort) is not None:
        raise CohortError(f"학번 '{cohort}'은 이미 있습니다.")
    row = Cohort(id=cohort, label=label.strip() or cohort)
    db.add(row)
    return row


def issue_runner_token(db: Session, cohort: str) -> tuple[str, bool]:
    """그 학번의 러너 토큰을 새로 낸다. 표에는 해시만 두므로 값은 이 반환값으로 한 번만 나간다.

    돌려주는 것: (토큰, 앞의 토큰을 바꿨나). 다시 내면 앞의 토큰은 죽는다. commit은 부르는 쪽이 한다."""
    row = _row(db, cohort)
    replaced = row.runner_token_hash is not None
    token = secrets.token_urlsafe(32)
    row.runner_token_hash = token_hash(token)
    return token, replaced


def set_auto_main_quiz(db: Session, cohort: str, on: bool) -> Cohort:
    row = _row(db, cohort)
    row.auto_main_quiz = bool(on)
    return row


def rename(db: Session, cohort: str, label: str) -> Cohort:
    row = _row(db, cohort)
    if not label.strip():
        raise CohortError("학번 이름이 비어 있습니다.")
    row.label = label.strip()
    return row


@lru_cache(maxsize=64)
def _criteria(cohort: str) -> dict[Any, Any]:
    """표 → 그 표에 붙일 조건. 문장에 든 표의 것만 골라 붙인다(`_scope`)."""
    # 안쪽 조회는 ORM 엔티티가 아니라 표로 쓴다. 엔티티로 쓰면 이 조건이 자기 안에 다시 붙는다.
    lectures, events = Lecture.__table__, TimetableEvent.__table__
    by_lecture, by_event = _keyed()
    conditions = {
        Lecture: Lecture.cohort == cohort,
        TimetableEvent: TimetableEvent.cohort == cohort,
        CourseAlias: CourseAlias.cohort == cohort,
        Notice: or_(Notice.cohort.is_(None), Notice.cohort == cohort),
    }
    if inherits(cohort):
        # 다른 학번의 것만 뺀다. 학번이 하나뿐이면 안쪽 조회가 비어 아무 줄도 안 빠진다.
        others = select(lectures.c.subject, lectures.c.run_id).where(lectures.c.cohort != cohort)
        other_events = select(events.c.id).where(events.c.cohort != cohort)
        conditions.update({cls: tuple_(cls.subject, cls.run_id).not_in(others) for cls in by_lecture})
        conditions.update({cls: cls.event_id.not_in(other_events) for cls in by_event})
    else:
        own = select(lectures.c.subject, lectures.c.run_id).where(lectures.c.cohort == cohort)
        own_ids = select(events.c.id).where(events.c.cohort == cohort)
        # 강의 키가 빈 줄은 강의의 것이 아니라 계정의 것이다(root_event의 Optional 제외 설정).
        conditions.update({cls: or_(cls.subject == "", tuple_(cls.subject, cls.run_id).in_(own)) for cls in by_lecture})
        conditions.update({cls: cls.event_id.in_(own_ids) for cls in by_event})
    return {cls.__table__: with_loader_criteria(cls, condition, include_aliases=True)
            for cls, condition in conditions.items()}


@event.listens_for(Session, "do_orm_execute")
def _scope(state) -> None:
    cohort = state.session.info.get(KEY)
    if cohort is None or state.execution_options.get("every_cohort"):
        return
    if state.is_select:
        # 이미 읽은 줄의 칸을 마저 읽는 것. 줄을 고르는 문장이 아니다.
        if state.is_column_load or state.is_relationship_load:
            return
    elif not (state.is_update or state.is_delete):
        return
    # 조건 마흔 개를 문장마다 다 붙이면 문장 하나에 1~2 ms가 든다(2026-12-07 실측). 문장에 든 표의 것만 붙인다.
    # 안쪽 조회·별칭·수정 대상까지 훑는다.
    criteria = _criteria(cohort)
    wanted = [criteria[table] for table in find_tables(state.statement, include_aliases=True, include_joins=True,
                                                       include_selects=True, include_crud=True) if table in criteria]
    if wanted:
        state.statement = state.statement.options(*wanted)


def _owners(db: Session, keys: list[tuple[str, str]]) -> dict[tuple[str, str], str]:
    """강의 키 → 그 강의의 학번. 학번을 가리지 않고 읽는다. 없는 강의는 빠진다."""
    if not keys:
        return {}
    rows = db.execute(
        select(Lecture.subject, Lecture.run_id, Lecture.cohort).where(tuple_(Lecture.subject, Lecture.run_id).in_(keys)),
        execution_options=EVERY_COHORT,
    )
    return {(subject, run_id): cohort for subject, run_id, cohort in rows}


def _owner(db: Session, subject: str, run_id: str) -> str | None:
    key = (nfc(subject), run_id)
    return _owners(db, [key]).get(key)


def taken_elsewhere(db: Session, subject: str, run_id: str) -> bool:
    """이 강의 키가 **다른** 학번에 이미 있는가. 강의 키와 R2 키는 학번을 가리지 않고 하나뿐이다.

    학번을 안 실은 세션(명령줄, 함수를 직접 부르는 검사)에는 「다른 학번」이 없다."""
    mine, owner = current(db), _owner(db, subject, run_id)
    return mine is not None and owner is not None and owner != mine


def lecture_shown(db: Session, subject: str, run_id: str) -> bool:
    """이 세션에 그 강의 키가 열려 있는가. DB를 안 거치는 것(캐시, 저장소 키)을 읽기 전에 묻는다.

    첫 학번은 다른 학번 것이 아니면 열려 있다(없는 강의도 — 그 판정은 경로의 일이다). 그 밖의 학번은 자기 강의여야 한다."""
    return bool(lectures_shown(db, [(subject, run_id)]))


def lectures_shown(db: Session, keys: list[tuple[str, str]]) -> set[tuple[str, str]]:
    """받은 강의 키 가운데 이 세션에 열려 있는 것. 받은 글자 그대로 돌려준다."""
    mine = current(db)
    if mine is None:
        return set(keys)
    owners = _owners(db, [(nfc(subject), run_id) for subject, run_id in keys])
    allowed = (None, mine) if inherits(mine) else (mine,)
    return {(subject, run_id) for subject, run_id in keys if owners.get((nfc(subject), run_id)) in allowed}


def events_shown(db: Session, event_ids: list[str]) -> list[str]:
    """받은 칸 id 가운데 이 세션에 열려 있는 것만, 받은 순서대로. 족보 문서는 칸 id로 저장소에서 바로 읽으므로 DB가 걸러 주지 않는다.

    첫 학번은 다른 학번의 칸만 빠진다(시간표에서 사라진 칸의 족보도 그대로 읽는다). 그 밖의 학번은 자기 칸만 남는다."""
    if not event_ids:
        return []
    mine = current(db)
    owners = dict(db.execute(
        select(TimetableEvent.id, TimetableEvent.cohort).where(TimetableEvent.id.in_(event_ids)),
        execution_options=EVERY_COHORT,
    ).all())
    if inherits(mine):
        return [event_id for event_id in event_ids if mine is None or owners.get(event_id) in (None, mine)]
    return [event_id for event_id in event_ids if owners.get(event_id) == mine]


def guard_path(request: Request | None, db: Session) -> None:
    """경로가 이 세션에 안 열린 강의·시간표 칸을 가리키면 404.

    조회는 어차피 걸러지지만, 줄을 새로 쓰는 경로가 강의를 안 읽고 쓰는 것과
    칸 id로 저장소를 바로 읽는 경로(족보)를 여기서 막는다.
    `request`가 없는 것은 문을 함수로 직접 부른 경우다(검사). 경로가 없으니 볼 것도 없다."""
    if request is None:
        return
    params = request.path_params
    subject, run_id, event_id = params.get("subject"), params.get("run_id"), params.get("event_id")
    if subject and run_id and not lecture_shown(db, str(subject), str(run_id)):
        raise HTTPException(status_code=404, detail="강의를 찾을 수 없습니다.")
    if event_id and not events_shown(db, [str(event_id)]):
        raise HTTPException(status_code=404, detail="시간표 칸을 찾을 수 없습니다.")
