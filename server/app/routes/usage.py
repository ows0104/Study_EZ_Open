"""누가 이 사이트를 쓰고 있는가. **읽기만 한다.**

2026-09-19 관리자 지시 — 「사용자별 사이트 이용현황을 내가 볼 수 있게 하고 싶어.」
Study_EZ 몫만 센다(땡시는 여기 없다 — 같은 날 범위를 그렇게 정했다).

    GET /api/admin/usage?window=block   사람마다 한 줄
    GET /api/admin/usage/{user_id}      그 사람의 강의별 내역 (이쪽은 기간을 안 자른다)
    GET /api/admin/usage/{user_id}/timeline?window=block   그 사람이 언제 무엇을 했나 (창 안, 시간순)

## 기간을 자른다

**누적은 질문에 답을 못 한다.** 한 번 찬 수는 안 줄어서, 두 달 전에 열심히 한
사람과 이번 주에 하는 사람이 같은 크기로 보인다. 그래서 요약의 수는 전부 **창
안에서만** 센다(2026-09-19 관리자 지시 — 「너무 오래된 것까지 영향을 주지 않게」).

    block   이번 블럭    지금 도는 블럭이 시작한 날부터 지금까지   ← 기본값
    prev    지난 블럭    그 앞 블럭의 시작부터 이번 블럭 시작까지
    week    최근 7일     복습의 하루 경계로 이레

**블럭은 표에서 읽는다**(`_blocks`). 이 저장소에서 블럭은 과목이고(`bundles.py`
첫 줄), 그 시작과 끝은 `lecture.date` 의 최소·최대다. 따로 적어 두는 자리를
만들지 않은 것은 그러면 강의가 늘 때마다 두 곳을 고쳐야 하기 때문이다.

**무엇을 쟀는지 같이 내보낸다**(`window.label`·`from`·`to`). 화면이 「이번 블럭」
이라고만 적으면 보는 사람이 그게 언제부터인지 모른다.

`lastAt` 만 창을 안 탄다. 「마지막으로 무엇이든 한 때」는 창을 자르면 뜻이 없다.

## 셀 수 있는 것과 없는 것

**옛 Quiz Bank(복습 카드) 풀이는 세지 않는다**(2026-12-06 관리자 지시 — 「이거는 아예 버려도 되겠는데?」).
기록 4천 줄이 49MB라 이 화면 7초의 대부분이 그것을 읽는 시간이었고, 풀이는 2026-11-03 뒤로 거의 없다.
**기록 자체는 그대로 있다**(`bank_state`·`bank_state_archive`) — 이 화면이 안 읽을 뿐이다.

**apkg 로 나간 풀이는 서버에 없다.** 덱은 안키에서 풀리고 그 진행은 안키가 든다.
그래서 여기 숫자는 *웹 평가·대화 저장·링크 클릭·파일 요청*이며, 이를 더해
「이 사람이 얼마나 공부했나」로 읽으면 안 된다.

`AssetGrab`은 파일 요청이다. 자동 첨부·브라우저 열기·직접 받기를 purpose로 구분하고,
과거 미분류는 unknown으로 유지한다. 요청은 전송/첨부 완료를 증명하지 않는다.

**기본 링크를 누가 열었는지는 링크로는 알 수 없다.** 강의당 하나이고
(`preview.share_url`) 누르면 그 길로 AI 쪽으로 가서 서버를 안 지난다. 세는 것은
**우리 화면에서 누른 것**뿐이라(`PreviewOpen`), 링크를 복사해 받은 사람이 연 것은
안 들어온다. **2026-09-19 부터만 있다** — 그 전은 0으로 보이므로 그 0을 가르라고
`opensSince`(그 표의 가장 오래된 줄)를 같이 낸다.

**접속 기록은 두지 않는다.** 표를 하나 세웠다가 같은 날 걷어냈다(관리자 지시 —
「접속기록표는 없애자. 어차피 마지막 접속으로 알 수 있다」). `lastAt` 이 그 답을
이미 하고, 표 하나를 덜 이고 간다.

`correct` 는 **본인이 찍은 것**이다(`_Attempt`). 자유회상 카드라 서버가 판정한
값이 아니므로 `selfCorrect` 로 낸다. 정답률로 그리면 안 되는 값이다.

## 0을 가른다

활동이 0인 줄은 두 가지다 — **안 쓴 사람**과 **아직 승인이 안 나 못 쓰는 사람.**
화면에는 같은 0으로 보인다. 그래서 `hasAccess`(`app_grant(studyez)`)를 같이 낸다.
루트 `CLAUDE.md` 의 함정 ③ 이 이것이다.
"""

from __future__ import annotations
from app.models.connections import ConnectionEvent
from app.models.lecture_notes import LectureMemo, NoteRead
from app.models.root_learning import RootEvent

from datetime import UTC, datetime, time, timedelta
from datetime import date as Date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import case, func, select, union
from sqlalchemy.orm import Session

from app import cohorts, srs
from app.auth import CurrentUser, require_admin
from app.database import get_db
from app.file_requests import FILE_PURPOSES, request_stats
from app.usage_actions import ACTION_GROUPS, ACTIONS, catalog, collect
from app.models.previews import UserReview
from app.models import (
    APP_STUDYEZ,
    PREVIEW_OPEN_KINDS,
    AppGrant,
    AssetGrab,
    BankFeedback,
    JokboMark,
    Lecture,
    MainAttempt,
    MainReviewLog,
    PreReviewLog,
    PreviewOpen,
    Profile,
    QuizAttempt,
    TimetableEvent,
    UserPreview,
)

router = APIRouter()

ROOT_FIELDS = ('rootStarts', 'rootAttempts', 'rootRatings', 'rootUndos', 'rootTiers', 'rootGenerations', 'rootGenerated',
               'rootSkips', 'rootExcludes', 'rootMine', 'rootMemos', 'rootMapViews')

# root_event 중 사람이 한 일로 세는 것. 세지 않는 것: publication(러너 게시)·focus/optional(과목 설정, 강의 없음)·
# map(풀이 중 지도 펼침 — 같은 화면의 map_view와 겹친다).
ROOT_KINDS = {'start':'rootStarts', 'rate':'rootRatings', 'undo':'rootUndos', 'tier':'rootTiers',
              'generation':'rootGenerations', 'generated':'rootGenerated', 'skip':'rootSkips',
              'exclude':'rootExcludes', 'mine':'rootMine', 'memo':'rootMemos', 'map_view':'rootMapViews'}

def _root_field(kind, attempted):
    """`attempted` 는 `payload.attempted` 를 글자로 꺼낸 값이다(`_attempted`)."""
    if kind == 'reveal' and _attempted(attempted):
        return 'rootAttempts'
    return ROOT_KINDS.get(kind)

# preview_open 의 만들기·복습 갈래 → 이용현황 칸. 열기(share/mine)는 `opens` 에 따로 둔다.
PREVIEW_FIELDS = {'create': 'previewCreates', 'screate': 'sharedCreates',
                  'rcreate': 'reviewCreates', 'rmine': 'reviewOpens'}


#: 「최근」 창의 크기. 블럭이 아직 없을 때의 기본이기도 하다.
WEEK_DAYS = 7

#: 화면이 고를 수 있는 창. 순서가 화면의 버튼 순서다.
WINDOW_KEYS = ("block", "prev", "week")


def _as_utc(when: datetime | None) -> datetime | None:
    """SQLite 는 시간대를 안 싣고 돌려준다. 내보내기 전에 여기서 붙인다."""
    if when is None:
        return None
    return when if when.tzinfo else when.replace(tzinfo=UTC)


def _iso(when: datetime | None) -> str | None:
    marked = _as_utc(when)
    return marked.isoformat() if marked else None


def _parse(iso: str | None) -> datetime | None:
    """`lastAt` 을 문자열로 들고 있으므로 견줄 때 되돌린다."""
    return datetime.fromisoformat(iso) if iso else None


def _latest(*times: datetime | None) -> datetime | None:
    found = [marked for marked in (_as_utc(when) for when in times) if marked]
    return max(found) if found else None


def _kst_midnight(day: Date) -> datetime:
    """그 날이 한국에서 시작하는 시각. 표의 시각은 전부 UTC 라 여기서 옮긴다."""
    return datetime.combine(day, time(), tzinfo=UTC) - srs.KST_OFFSET


def _blocks(db: Session) -> list[tuple[str, Date, Date]]:
    """블럭을 끝난 순으로. **블럭은 과목이고 그 범위는 강의 날짜다.**

    따로 적어 두는 자리를 안 만든 이유는 모듈 첫머리에 있다 — 강의가 늘 때마다
    두 곳을 고쳐야 하는 값은 한쪽만 고쳐진다.
    """
    rows = db.execute(
        select(Lecture.subject, func.min(Lecture.date), func.max(Lecture.date)).group_by(
            Lecture.subject
        )
    ).all()
    return sorted(((subject, start, end) for subject, start, end in rows), key=lambda row: row[2])


def _window(db: Session, key: str, now: datetime) -> dict[str, Any]:
    """무엇을 재는 창인가. `from`·`to` 는 UTC 시각이고 `to` 가 `None` 이면 지금까지다.

    **블럭이 없으면 이레로 내려앉는다.** 학기 첫날처럼 강의가 한 편도 없는 날에
    빈 화면을 주지 않기 위해서다 — 그때는 `key` 가 `week` 로 바뀌어 돌아가므로
    화면이 고른 것과 잰 것이 어긋나지 않는다.
    """
    week = {
        "key": "week",
        "label": f"최근 {WEEK_DAYS}일",
        "from": srs.day_start(now) - timedelta(days=WEEK_DAYS - 1),
        "to": None,
    }
    if key == "week":
        return week

    blocks = _blocks(db)
    today = srs.day_key(now)
    # 이번 블럭 = 이미 시작한 것 중 가장 늦게 끝나는 것. 학기 끝에 서 있으면
    # 마지막 블럭이 그대로 「이번」이다 — 그 편을 아직 보는 사람이 있다.
    started = [block for block in blocks if block[1] <= today]
    if not started:
        return week
    current = started[-1]
    if key == "prev":
        if len(started) < 2:
            return week
        previous = started[-2]
        return {
            "key": "prev",
            "label": f"지난 블럭 · {previous[0]}",
            "from": _kst_midnight(previous[1]),
            "to": _kst_midnight(current[1]),
        }
    return {
        "key": "block",
        "label": f"이번 블럭 · {current[0]}",
        "from": _kst_midnight(current[1]),
        "to": None,
    }


def _within(stamp: Any, window: dict[str, Any]) -> list[Any]:
    """창으로 자르는 조건. `to` 가 없으면 지금까지라 조건이 하나다."""
    bounds = [stamp >= window["from"]]
    if window["to"] is not None:
        bounds.append(stamp < window["to"])
    return bounds


def _count_by_user(db: Session, model: Any, stamp: Any, window: dict[str, Any]) -> dict[str, int]:
    """창 안의 줄 수를 사람마다. 카드 한 장이 한 줄이다(`_Attempt`)."""
    rows = db.execute(
        select(model.user_id, func.count()).where(*_within(stamp, window)).group_by(model.user_id)
    ).all()
    return {user_id: int(count) for user_id, count in rows}


def _lecture_counts(db: Session, *sources: Any) -> dict[str, int]:
    """사람마다 편 수. 표가 여럿이면 `union` 이 겹치는 편을 지운다."""
    inner = union(*sources).subquery() if len(sources) > 1 else sources[0].distinct().subquery()
    rows = db.execute(select(inner.c.user_id, func.count()).group_by(inner.c.user_id)).all()
    return {user_id: int(count) for user_id, count in rows}


def _attempted(value: Any) -> bool:
    """`payload.attempted` 를 글자로 꺼낸 값. Postgres 는 'true', SQLite 는 1 을 준다."""
    return str(value).lower() in ('true', '1')


def _file_activity(db: Session, user_id: str | None = None):
    query = select(AssetGrab)
    if user_id is not None:
        query = query.where(AssetGrab.user_id == user_id)
    for grab in db.scalars(query):
        for purpose, stats in request_stats(grab).items():
            yield grab, purpose, stats


@router.get("/usage")
def usage(
    window: str = Query("block"),
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """사람마다 한 줄. **가입한 사람 전부가 온다** — 안 쓴 줄도 답이다.

    수는 **창 안에서만** 센다(모듈 첫머리). 정렬만 창을 안 탄다 — 마지막 활동
    최신순이라 창을 바꿔도 줄 순서가 안 흔들리고, 그래야 같은 사람을 창마다
    견줄 수 있다.
    """
    now = datetime.now(UTC)
    if window not in WINDOW_KEYS:
        raise HTTPException(status_code=422, detail=f"없는 기간입니다: {window}")
    span = _window(db, window, now)

    granted = set(db.scalars(select(AppGrant.user_id).where(AppGrant.app == APP_STUDYEZ)).all())
    # 푼 카드. **한 줄이 한 장이다** — 같은 카드를 세 번 봐도 줄은 하나고,
    # `answered_at` 은 마지막으로 찍은 때라 그 장이 창 안에 있었는지를 말한다.
    pre_cards = _count_by_user(db, QuizAttempt, QuizAttempt.answered_at, span)
    connection_saves = _count_by_user(db, ConnectionEvent, ConnectionEvent.created_at, span)
    question_reports = _count_by_user(db, BankFeedback, BankFeedback.created_at, span)
    jokbo_answers = _count_by_user(db, JokboMark, JokboMark.answered_at, span)
    # 강의록 회독: 지운 회독은 줄이 없어 세지 않는다. 메모: 창 안에 마지막으로 고친 강의 수.
    note_reads = _count_by_user(db, NoteRead, NoteRead.created_at, span)
    memos = _count_by_user(db, LectureMemo, LectureMemo.updated_at, span)
    # **줄을 받지 않고 DB가 세게 한다.** root_event 의 `result` 는 풀이 상태를, `payload` 는 답 확인
    # 내용을 싣고 있다(reveal 2만 줄에 14MB). 세는 데 필요한 것은 갈래와 `payload.attempted` 뿐이다.
    attempted = RootEvent.payload['attempted'].as_string()
    root_metrics: dict[str, dict[str, int]] = {}
    for uid, kind, tried, count in db.execute(
        select(RootEvent.user_id, RootEvent.kind, attempted, func.count())
        .where(*_within(RootEvent.created_at, span))
        .group_by(RootEvent.user_id, RootEvent.kind, attempted)
    ):
        field = _root_field(kind, tried)
        if field:
            metrics = root_metrics.setdefault(uid, {})
            metrics[field] = metrics.get(field, 0) + int(count)
    main_cards = _count_by_user(db, MainAttempt, MainAttempt.answered_at, span)
    preview_saves = {
        uid: int(count) for uid, count in db.execute(
            select(UserPreview.user_id, func.count()).where(
                UserPreview.conversation_url != "", *_within(UserPreview.updated_at, span)
            ).group_by(UserPreview.user_id)
        )
    }
    file_lectures: dict[tuple[str, str], set[tuple[str, str]]] = {}
    for grab, purpose, stats in _file_activity(db):
        at = _parse(stats["lastAt"])
        if at >= span["from"] and (span["to"] is None or at < span["to"]):
            file_lectures.setdefault((grab.user_id, purpose), set()).add((grab.subject, grab.run_id))
    # 받은 덱·연 링크는 **편으로 센다.** 횟수는 「다시 받으러 왔다」를 말할 뿐이고,
    # 관리자가 묻는 것은 「몇 편을 챙겼나」다.
    grab_lectures = _lecture_counts(
        db,
        select(AssetGrab.user_id, AssetGrab.subject, AssetGrab.run_id).where(
            *_within(AssetGrab.last_at, span)
        ),
    )
    opens: dict[str, dict[str, int]] = {}
    creates: dict[str, dict[str, int]] = {}
    for uid, kind, lectures in db.execute(
        select(PreviewOpen.user_id, PreviewOpen.kind, func.count())
        .where(*_within(PreviewOpen.last_at, span))
        .group_by(PreviewOpen.user_id, PreviewOpen.kind)
    ).all():
        if kind in PREVIEW_FIELDS:
            creates.setdefault(uid, {})[PREVIEW_FIELDS[kind]] = int(lectures)
        elif kind in PREVIEW_OPEN_KINDS:
            opens.setdefault(uid, dict.fromkeys(PREVIEW_OPEN_KINDS, 0))[kind] = int(lectures)
    review_saves = {
        uid: int(count) for uid, count in db.execute(
            select(UserReview.user_id, func.count()).where(
                UserReview.conversation_url != "", *_within(UserReview.updated_at, span)
            ).group_by(UserReview.user_id)
        )
    }

    # ── 여기부터는 창을 안 탄다. 「마지막으로 무엇이든 한 때」와 사람의 설정이다.
    last_seen: dict[str, datetime | None] = {}
    for model, stamp in (
        (QuizAttempt, QuizAttempt.answered_at),
        (MainAttempt, MainAttempt.answered_at),
        (PreReviewLog, PreReviewLog.reviewed_at),
        (MainReviewLog, MainReviewLog.reviewed_at),
        (AssetGrab, AssetGrab.last_at),
        (PreviewOpen, PreviewOpen.last_at),
        (UserPreview, UserPreview.updated_at),
        (UserReview, UserReview.updated_at),
        (ConnectionEvent, ConnectionEvent.created_at),
        (RootEvent, RootEvent.created_at),
        (BankFeedback, BankFeedback.created_at),
        (JokboMark, JokboMark.answered_at),
        (NoteRead, NoteRead.created_at),
        (LectureMemo, LectureMemo.updated_at),
    ):
        for uid, last in db.execute(
            select(model.user_id, func.max(stamp)).group_by(model.user_id)
        ).all():
            last_seen[uid] = _latest(last, last_seen.get(uid))
    # **개인 대화만 센다.** 빈 줄은 저장했다 지운 자리라 「만든 적 있다」가 아니다.
    previews = {
        uid: int(count)
        for uid, count in db.execute(
            select(UserPreview.user_id, func.count())
            .where(UserPreview.conversation_url != "")
            .group_by(UserPreview.user_id)
        ).all()
    }

    rows: list[dict[str, Any]] = []
    # 자기 학번 사람만. 수는 강의 키로 세므로 세션의 학번 조건이 이미 이 학번의 활동으로 묶는다.
    for profile in db.scalars(select(Profile).where(cohorts.people(user.cohort, platform=user.is_admin))).all():
        uid = profile.id
        rows.append(
            {
                "id": uid,
                "connectionSaves": connection_saves.get(uid, 0),
                "questionReports": question_reports.get(uid, 0),
                "jokboAnswers": jokbo_answers.get(uid, 0),
                "noteReads": note_reads.get(uid, 0),
                "memos": memos.get(uid, 0),
                **{field: root_metrics.get(uid, {}).get(field, 0) for field in ROOT_FIELDS},
                "email": profile.email,
                "isAdmin": profile.is_admin,
                # 0이 「안 썼다」인지 「못 썼다」인지를 가르는 값이다. 위를 보라.
                "hasAccess": uid in granted,
                "joinedAt": _iso(profile.created_at),
                "lastAt": _iso(last_seen.get(uid)),
                # ── 창 안의 값 셋. 화면의 칸과 하나씩 짝이다.
                "cards": pre_cards.get(uid, 0) + main_cards.get(uid, 0),
                "quizzes": {"pre": pre_cards.get(uid, 0), "main": main_cards.get(uid, 0)},
                "previewSaves": preview_saves.get(uid, 0),
                **{field: creates.get(uid, {}).get(field, 0) for field in PREVIEW_FIELDS.values()},
                "reviewSaves": review_saves.get(uid, 0),
                "fileRequests": {purpose: len(file_lectures.get((uid, purpose), set()))
                                 for purpose in FILE_PURPOSES},
                "decks": grab_lectures.get(uid, 0),
                "opens": opens.get(uid, dict.fromkeys(PREVIEW_OPEN_KINDS, 0)),
                # ── 창을 안 타는 것. 펴서 보는 자리에 쓴다.
                "previews": previews.get(uid, 0),
                "prompt": {
                    "custom": bool(profile.preview_prompt.strip()),
                    "chars": len(profile.preview_prompt.strip()),
                },
            }
        )

    for row in rows:
        row["activities"] = collect(row)

    # 쓰는 사람이 위, 한 번도 안 연 사람이 아래. 안 연 사람끼리는 가입 순이라
    # **승인하고 안 들어온 사람이 맨 밑에 모인다.**
    active = sorted(
        (row for row in rows if row["lastAt"]), key=lambda row: row["lastAt"], reverse=True
    )
    idle = sorted((row for row in rows if not row["lastAt"]), key=lambda row: row["joinedAt"] or "")

    return {
        "now": now.isoformat(),
        "window": {
            # 고른 것이 아니라 **실제로 잰 것**이다. 블럭이 없으면 여기가 week 로 온다.
            "key": span["key"],
            "label": span["label"],
            "from": _iso(span["from"]),
            "to": _iso(span["to"]),
        },
        "windows": [{"key": key, "label": _window(db, key, now)["label"]} for key in WINDOW_KEYS],
        # **언제부터 남았는가.** 이 값이 없으면 화면이 0을 「안 했다」로 그린다.
        "opensSince": _iso(db.scalar(select(func.min(PreviewOpen.first_at)).where(PreviewOpen.kind.in_(PREVIEW_OPEN_KINDS)))),
        "users": active + idle,
        "activityCatalog": catalog(),
        "activityGroups": ACTION_GROUPS,
    }


@router.get("/usage/{user_id}")
def usage_detail(
    user_id: str,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """한 사람이 강의마다 무엇을 했는가. 최근에 손댄 편이 먼저다.

    **강의가 지워져도 줄은 남는다.** `asset_grab` 에는 `lecture` 로 가는 외래키가
    없어서(표 정의를 보라) 편이 사라진 뒤에도 받아 간 기록이 남는다. 그런 줄의
    제목은 비어 있고, 화면은 `run_id` 로 그린다 — 조용히 버리면 받아 간 수가
    요약과 안 맞는다.
    """
    profile = cohorts.person(db, user_id, user.cohort, platform=user.is_admin)
    if profile is None:
        raise HTTPException(status_code=404, detail="계정을 찾을 수 없습니다.")

    def empty() -> dict[str, Any]:
        return {
            "pre": {"cards": 0, "selfCorrect": 0, "grades": 0},
            "main": {"cards": 0, "selfCorrect": 0, "grades": 0},
            "grabs": [],
            "fileRequests": [],
            "preview": False,
            "previewSavedAt": None,
            "connectionSaves": {"count": 0, "lastAt": None},
            "questionReports": {"count": 0, "lastAt": None},
            "jokboAnswers": {"count": 0, "lastAt": None},
            "noteReads": {"count": 0, "lastAt": None},
            "memo": {"count": 0, "lastAt": None},
            **{field: {"count":0,"lastAt":None} for field in ROOT_FIELDS},
            **{field: {"count": 0, "lastAt": None} for field in PREVIEW_FIELDS.values()},
            "review": False,
            "reviewSavedAt": None,
            "quizLastAt": {"pre": None, "main": None},
            # 우리 화면에서 이 편의 링크를 누른 횟수. 갈래로 갈라 둔다.
            "opens": dict.fromkeys(PREVIEW_OPEN_KINDS, 0),
            "opensAt": dict.fromkeys(PREVIEW_OPEN_KINDS, None),
            "lastAt": None,
        }

    lectures: dict[tuple[str, str], dict[str, Any]] = {}

    def slot(subject: str, run_id: str) -> dict[str, Any]:
        return lectures.setdefault((subject, run_id), empty())

    for subject, run_id, count, last in db.execute(select(
        ConnectionEvent.subject, ConnectionEvent.run_id, func.count(), func.max(ConnectionEvent.created_at)
    ).where(ConnectionEvent.user_id == user_id).group_by(ConnectionEvent.subject, ConnectionEvent.run_id)):
        row = slot(subject, run_id)
        row['connectionSaves'] = {'count': count, 'lastAt': _iso(last)}
        row['lastAt'] = _iso(_latest(last, _parse(row['lastAt'])))

    for subject, run_id, count, last in db.execute(select(
        NoteRead.subject, NoteRead.run_id, func.count(), func.max(NoteRead.created_at)
    ).where(NoteRead.user_id == user_id).group_by(NoteRead.subject, NoteRead.run_id)):
        row = slot(subject, run_id)
        row['noteReads'] = {'count': count, 'lastAt': _iso(last)}
        row['lastAt'] = _iso(_latest(last, _parse(row['lastAt'])))

    for memo in db.scalars(select(LectureMemo).where(LectureMemo.user_id == user_id)):
        row = slot(memo.subject, memo.run_id)
        row['memo'] = {'count': 1, 'lastAt': _iso(memo.updated_at)}
        row['lastAt'] = _iso(_latest(memo.updated_at, _parse(row['lastAt'])))

    for subject, run_id, count, last in db.execute(select(
        BankFeedback.subject, BankFeedback.run_id, func.count(), func.max(BankFeedback.created_at)
    ).where(BankFeedback.user_id == user_id).group_by(BankFeedback.subject, BankFeedback.run_id)):
        row = slot(subject, run_id)
        row['questionReports'] = {'count': count, 'lastAt': _iso(last)}
        row['lastAt'] = _iso(_latest(last, _parse(row['lastAt'])))

    # 족보는 시간표 칸에 붙는다. 그 칸에 이어진 강의가 있으면 그 줄에, 없으면 칸 id로 한 줄.
    for event_id, count, last in db.execute(select(
        JokboMark.event_id, func.count(), func.max(JokboMark.answered_at)
    ).where(JokboMark.user_id == user_id, JokboMark.answered_at.is_not(None)).group_by(JokboMark.event_id)):
        linked = db.scalars(select(Lecture).where(Lecture.timetable_event_id == event_id)).first()
        tt = None if linked else db.get(TimetableEvent, event_id)
        row = slot(*((linked.subject, linked.run_id) if linked else ((tt.course if tt else '') or '족보', event_id)))
        row['jokboAnswers'] = {'count': count, 'lastAt': _iso(last)}
        row['lastAt'] = _iso(_latest(last, _parse(row['lastAt'])))

    # 줄을 받지 않고 DB가 강의·갈래마다 센다 — 위 `usage` 의 같은 자리를 보라.
    attempted = RootEvent.payload['attempted'].as_string()
    for subject, run_id, kind, tried, count, last in db.execute(select(
        RootEvent.subject, RootEvent.run_id, RootEvent.kind, attempted, func.count(), func.max(RootEvent.created_at)
    ).where(RootEvent.user_id == user_id).group_by(RootEvent.subject, RootEvent.run_id, RootEvent.kind, attempted)):
        field = _root_field(kind, tried)
        if field:
            row = slot(subject, run_id)
            row[field]['count'] += int(count)
            row[field]['lastAt'] = _iso(_latest(last, _parse(row[field]['lastAt'])))
            row['lastAt'] = _iso(_latest(last, _parse(row['lastAt'])))

    for track, model in (("pre", QuizAttempt), ("main", MainAttempt)):
        rows = db.execute(
            select(
                model.subject,
                model.run_id,
                func.count(),
                # **`cast(bool AS int)` 을 쓰지 않는다.** SQLite 는 받지만 표준이
                # 아니고, 옮겨 갈 DB 마다 되는지 다시 재야 한다. `case` 는 어디서나 같다.
                func.sum(case((model.correct, 1), else_=0)),
                func.max(model.answered_at),
            )
            .where(model.user_id == user_id)
            .group_by(model.subject, model.run_id)
        ).all()
        for subject, run_id, cards, correct, last in rows:
            row = slot(subject, run_id)
            # 서버가 판정한 값이 아니다. 이름이 그렇게 말한다.
            row[track].update(cards=int(cards), selfCorrect=int(correct or 0))
            row["quizLastAt"][track] = _iso(last)
            row["lastAt"] = _iso(_latest(last, _parse(row["lastAt"])))

    for track, model, stamp in (
        ("pre", PreReviewLog, PreReviewLog.reviewed_at),
        ("main", MainReviewLog, MainReviewLog.reviewed_at),
    ):
        rows = db.execute(
            select(model.subject, model.run_id, func.count(), func.max(stamp))
            .where(model.user_id == user_id)
            .group_by(model.subject, model.run_id)
        ).all()
        for subject, run_id, grades, last in rows:
            row = slot(subject, run_id)
            row[track]["grades"] = int(grades)
            row["quizLastAt"][track] = _iso(_latest(last, _parse(row["quizLastAt"][track])))
            row["lastAt"] = _iso(_latest(last, _parse(row["lastAt"])))

    for grab, purpose, stats in _file_activity(db, user_id):
        row = slot(grab.subject, grab.run_id)
        if grab.kind not in row["grabs"]:
            row["grabs"].append(grab.kind)
        row["fileRequests"].append({"kind": grab.kind, "purpose": purpose, **stats})
        row["lastAt"] = _iso(_latest(_parse(stats["lastAt"]), _parse(row["lastAt"])))

    for subject, run_id, kind, times, last in db.execute(
        select(
            PreviewOpen.subject, PreviewOpen.run_id, PreviewOpen.kind, PreviewOpen.count, PreviewOpen.last_at
        ).where(PreviewOpen.user_id == user_id)
    ).all():
        row = slot(subject, run_id)
        if kind in PREVIEW_FIELDS:
            row[PREVIEW_FIELDS[kind]] = {"count": int(times or 0), "lastAt": _iso(last)}
        elif kind in PREVIEW_OPEN_KINDS:
            row["opens"][kind] = int(times or 0)
            row["opensAt"][kind] = _iso(last)
        row["lastAt"] = _iso(_latest(last, _parse(row["lastAt"])))

    for subject, run_id, last in db.execute(
        select(UserPreview.subject, UserPreview.run_id, UserPreview.updated_at).where(
            UserPreview.user_id == user_id, UserPreview.conversation_url != ""
        )
    ).all():
        row = slot(subject, run_id)
        row["preview"] = True
        row["previewSavedAt"] = _iso(last)
        row["lastAt"] = _iso(_latest(last, _parse(row["lastAt"])))

    for subject, run_id, last in db.execute(
        select(UserReview.subject, UserReview.run_id, UserReview.updated_at).where(
            UserReview.user_id == user_id, UserReview.conversation_url != ""
        )
    ).all():
        row = slot(subject, run_id)
        row["review"] = True
        row["reviewSavedAt"] = _iso(last)
        row["lastAt"] = _iso(_latest(last, _parse(row["lastAt"])))

    titles = {
        (lecture.subject, lecture.run_id): lecture
        for lecture in db.scalars(select(Lecture)).all()
    }
    out = []
    for (subject, run_id), row in lectures.items():
        lecture = titles.get((subject, run_id))
        row["grabs"].sort()
        row["fileRequests"].sort(key=lambda item: (item["lastAt"], item["kind"], item["purpose"]), reverse=True)
        row["activities"] = collect(row, detail=True)
        out.append(
            {
                "subject": subject,
                "runId": run_id,
                # 지워진 편은 제목이 없다. 화면이 `run_id` 로 그린다 — 위를 보라.
                "title": lecture.title if lecture else "",
                "date": lecture.date.isoformat() if lecture else None,
                **row,
            }
        )
    out.sort(key=lambda row: (row["lastAt"] or "", row["runId"]), reverse=True)

    return {
        "user": {
            "id": profile.id,
            "email": profile.email,
            # 고쳐 쓴 사람만 값이 있다. 빈 문자열은 「기본 문구를 쓴다」는 뜻이다.
            "previewPrompt": profile.preview_prompt.strip(),
        },
        "now": datetime.now(UTC).isoformat(),
        "lectures": out,
        "activityCatalog": catalog(),
        "activityGroups": ACTION_GROUPS,
    }


#: 이만큼 조용하면 다른 묶음으로 본다. 한 번 앉아서 한 일을 한 줄로 읽으려는 값이다.
SESSION_GAP = timedelta(minutes=30)

#: 수집 칸 → 행동 코드. 이름·단위는 `usage_actions.ACTIONS` 한 곳에만 있다.
_ACTION_OF = {action.summary_path: action.key for action in ACTIONS}


def _inside(at: datetime | None, window: dict[str, Any]) -> bool:
    return bool(at) and at >= window["from"] and (window["to"] is None or at < window["to"])


@router.get("/usage/{user_id}/timeline")
def usage_timeline(
    user_id: str,
    window: str = Query("block"),
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """한 사람이 **언제 무엇을 했는가**(2026-12-06 관리자 지시 — 「이 사람이 (어느 시간에) 무슨
    행동을 했는지가 궁금」). 창 안의 기록을 시간순으로 놓고, 30분 넘게 조용하면 묶음을 가른다.
    묶음 안에서는 강의·행동마다 한 줄로 합친다 — 답 확인 200번이 200줄로 오지 않는다.

    **줄마다 시각이 남는 기록**(Main Quiz·연결 학습·제보·회독·예습/복습 퀴즈 평가)은 한 번이 한 건이다.
    **마지막 시각만 남는 기록**(족보 문항·링크 열기·대화 만들기·링크 저장·메모·자료 요청)은 그 마지막
    시각에 한 건으로만 선다 — 그 전에 몇 번 했는지는 표가 들고 있지 않다. 화면이 이 차이를 적는다.
    """
    profile = cohorts.person(db, user_id, user.cohort, platform=user.is_admin)
    if profile is None:
        raise HTTPException(status_code=404, detail="계정을 찾을 수 없습니다.")
    if window not in WINDOW_KEYS:
        raise HTTPException(status_code=422, detail=f"없는 기간입니다: {window}")
    now = datetime.now(UTC)
    span = _window(db, window, now)

    events: list[tuple[datetime, str, str, str, str]] = []

    def add(at: datetime | None, action: str, subject: str, run_id: str, note: str = "") -> None:
        marked = _as_utc(at)
        if _inside(marked, span):
            events.append((marked, action, subject, run_id, note))

    attempted = RootEvent.payload['attempted'].as_string()
    for at, kind, tried, subject, run_id in db.execute(
        select(RootEvent.created_at, RootEvent.kind, attempted, RootEvent.subject, RootEvent.run_id)
        .where(RootEvent.user_id == user_id, *_within(RootEvent.created_at, span))
    ):
        field = _root_field(kind, tried)
        if field:
            add(at, _ACTION_OF[(field,)], subject, run_id)

    for model, stamp, action in (
        (ConnectionEvent, ConnectionEvent.created_at, 'connection_save'),
        (BankFeedback, BankFeedback.created_at, 'question_report'),
        (NoteRead, NoteRead.created_at, 'note_read'),
        (LectureMemo, LectureMemo.updated_at, 'lecture_memo'),
        # 평가 한 번이 한 줄이다(`_ReviewLog`). 되돌린 평가는 줄이 없어 서지 않는다.
        (PreReviewLog, PreReviewLog.reviewed_at, 'pre_quiz_answer'),
        (MainReviewLog, MainReviewLog.reviewed_at, 'main_quiz_answer'),
    ):
        for at, subject, run_id in db.execute(
            select(stamp, model.subject, model.run_id).where(model.user_id == user_id, *_within(stamp, span))
        ):
            add(at, action, subject, run_id)

    for model, saved in ((UserPreview, 'personal_preview_saved'), (UserReview, 'personal_review_saved')):
        for at, subject, run_id in db.execute(
            select(model.updated_at, model.subject, model.run_id).where(
                model.user_id == user_id, model.conversation_url != "", *_within(model.updated_at, span))
        ):
            add(at, saved, subject, run_id)

    link_actions = {action.preview_kind: action.key for action in ACTIONS if action.preview_kind}
    for at, subject, run_id, kind in db.execute(
        select(PreviewOpen.last_at, PreviewOpen.subject, PreviewOpen.run_id, PreviewOpen.kind)
        .where(PreviewOpen.user_id == user_id, *_within(PreviewOpen.last_at, span))
    ):
        if kind in link_actions:
            add(at, link_actions[kind], subject, run_id)

    for grab, purpose, stats in _file_activity(db, user_id):
        add(_parse(stats["lastAt"]), f"file_{purpose}", grab.subject, grab.run_id, grab.kind)

    lectures = db.scalars(select(Lecture)).all()
    by_slot = {lecture.timetable_event_id: lecture for lecture in lectures if lecture.timetable_event_id}
    # 족보는 시간표 칸에 붙는다. 이어진 강의가 있으면 그 강의로, 없으면 칸 id로 선다(`usage_detail`과 같다).
    for at, event_id in db.execute(
        select(JokboMark.answered_at, JokboMark.event_id)
        .where(JokboMark.user_id == user_id, *_within(JokboMark.answered_at, span))
    ):
        linked = by_slot.get(event_id)
        if linked:
            add(at, 'jokbo_answer', linked.subject, linked.run_id)
        else:
            slot = db.get(TimetableEvent, event_id)
            add(at, 'jokbo_answer', (slot.course if slot else '') or '족보', event_id)

    titles = {(lecture.subject, lecture.run_id): lecture.title for lecture in lectures}
    events.sort(key=lambda event: event[0])
    sessions: list[dict[str, Any]] = []
    for at, action, subject, run_id, note in events:
        if not sessions or at - sessions[-1]["_to"] > SESSION_GAP:
            sessions.append({"_from": at, "_to": at, "_items": {}})
        session = sessions[-1]
        session["_to"] = at
        item = session["_items"].setdefault((subject, run_id, action), {
            "subject": subject, "runId": run_id, "title": titles.get((subject, run_id), ""),
            "action": action, "count": 0, "notes": []})
        item["count"] += 1
        if note and note not in item["notes"]:
            item["notes"].append(note)

    return {
        "user": {"id": profile.id, "email": profile.email},
        "now": now.isoformat(),
        "window": {"key": span["key"], "label": span["label"], "from": _iso(span["from"]), "to": _iso(span["to"])},
        "gapMinutes": int(SESSION_GAP.total_seconds() // 60),
        # 최근 묶음이 먼저. 묶음 안의 줄은 처음 한 순서다.
        "sessions": [{"from": _iso(session["_from"]), "to": _iso(session["_to"]),
                      "items": list(session["_items"].values())} for session in reversed(sessions)],
    }
