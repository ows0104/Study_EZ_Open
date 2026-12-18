"""경로 목록이 안 바뀌었는가. **구조를 고칠 때 쓰는 자다.**

2026-09-14 에 `routes/spotter.py` 1008줄을 관심사 다섯으로 가르면서 세웠다.
그런 리팩터의 위험은 예외가 아니라 **조용한 사라짐**이다 — 라우터를 묶는 순서를
잘못 두거나 `include_router` 를 하나 빼먹으면 경로가 통째로 없어지는데, 서버는
멀쩡히 뜨고 나머지 검사도 다 통과한다. 사라진 경로를 부르는 화면만 404를 받는다.

그래서 여기서는 **경로와 메서드의 목록**만 본다. 응답의 내용은 다른 검사들이 본다.

    server/.venv/Scripts/python.exe -m tests.test_route_contract

목록이 바뀌면 먼저 **왜 바뀌었는지 답하고**, 의도한 것이면 그때 `ROUTES` 를 고친다.
숫자를 먼저 맞추면 이 검사는 아무것도 안 막는다.
"""

from __future__ import annotations

import os
from pathlib import Path

_TMP = Path(__file__).resolve().parent.parent / "local_test_data"
_TMP.mkdir(exist_ok=True)
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_TMP / 'routes.db'}")
os.environ.setdefault("ENVIRONMENT", "local-test")

from app.main import app  # noqa: E402


def check_bank_schema_identity():
    # General site feedback also defines FeedbackIn. Moving the bank handler
    # must not rename its published component or leave forward types unresolved.
    schema = app.openapi()
    body = schema['paths']['/api/lectures/{subject}/{run_id}/bank/feedback']['post']['requestBody']
    assert body['content']['application/json']['schema'] == {
        '$ref': '#/components/schemas/app__routes__bank__FeedbackIn'}


# 2026-09-14 의 목록. 가르기 전과 후가 한 줄도 다르지 않은 것을 확인한 값이다.
#
# 2026-09-21 에 한 줄이 늘었다 — `GET …/deck-job`. 관리자가 아닌 사람도 덱이
# 만들어지는 진행을 보게 하라는 지시였고, 관리자 경로(`/api/admin/…/prequiz-job`)를
# 열어 주는 대신 **주는 칸을 덜어 낸 경로를 따로 세웠다**(`routes/lectures.py`).
#
# 2026-09-23 에 넷이 늘었다 — `…/card-review` 와 `…/cards/…`. 문지기가 결함 카드를
# 막는 대신 올리고, 관리자가 사이트에서 고치거나 빼게 하라는 지시였다(`routes/cards.py`).
# 같은 날 하나 더 — `GET …/card-edits`. 러너가 그 판정을 당겨 가 덱에도 얹는다.
#
# 2026-09-24 에 하나가 늘었다 — `POST …/prequiz-jobs/{job_id}/choose`. 러너가 만들기
# 전에 전략을 물으면 관리자가 거기서 고른다(표시해 둔 편만 묻는다).
#
# 2026-10-04 에 넷이 늘었다 — 공지사항. 읽기 `GET /api/notices` 와 관리자의
# 쓰기·고치기·지우기(`routes/notices.py`). 운영을 시작하며 관리자가 세우라고 했다.
#
# 같은 날 열둘이 늘었다 — Quiz Bank(`routes/bank.py`). 관리자는 ChatGPT 응답을 넣고 열고,
# 러너는 그것을 받아 정리한 결과를 올리고, 학생은 서버 Study Engine 으로 푼다. 복습 줄 개편을
# 「공부까지 사이트로」 옮기라는 관리자 지시였다.
#
# 같은 날 둘이 더 — `GET|PUT /api/admin/bank-feedback`. 학생이 누른 「문제 있음」을 관리자가
# 편을 가로질러 보고 반영했다·그대로 둔다를 적는다(관리 화면 「Quiz Bank 신고」 탭).
# 2026-11-23 에 둘이 늘었다 — `GET …/card-review/count` 와 `GET …/bank-feedback/count`. 관리 화면이 뜰 때
# 탭 이름 옆 숫자만 읽고 목록은 탭을 열 때 읽게 했다(신고 목록이 Main-Quiz 원본 82 MB를 읽어 화면 전체를 늦췄다).
# 2026-12-03 에 둘이 늘었다 — `GET`·`PUT /api/me/shortcuts`. 풀이 화면 단축키를 계정마다 저장한다.
# 2026-12-08 에 둘이 늘었다 — `GET`·`PATCH /api/me/preferences`. 화면 스위치 값을 계정마다 저장한다.
# 2026-12-08 에 하나가 늘었다 — `POST /api/me/withdraw`. 설정 계정 탭의 회원 탈퇴(app/withdrawal.py, docs/changes/2026-12-08-settings-layout-fold).
# 2026-12-10 에 하나가 늘었다 — `GET /api/me/memo-collection`. 자유 노트의 「메모 모음」(routes/memo_collection.py,
# docs/changes/2026-12-10-memo-collection): 퀴즈·족보 「내 메모」를 강의별로 모아 읽기만 한다.
# 2026-12-17 에 하나가 늘었다 — `PUT /api/me/name`. 가입 때 적는 이름(routes/me.py, docs/changes/2026-12-17-signup-name).
# 2026-12-07 에 여덟이 늘었다 — 학번(`routes/cohorts.py`, docs/changes/2026-12-07-cohort-spaces).
# 본인이 학번을 고르고(`GET /api/cohorts`, `PUT /api/me/cohort`), 관리 화면이 학번을 보고 열고
# 이름·러너 토큰·자동 Main-Quiz를 다루며, 플랫폼 관리자가 운영자를 세운다(`PUT …/users/{user_id}/operator`).
# 2026-10-06: 개인 복습 대화를 예습과 별도로 저장하는 my-review 경로.
# 2026-11-06: Main Quiz 공통 진입에서 기존 공개·계정·중지 조건을 지키며
# 검토된 새 자료와 기존 은행을 고르는 읽기 전용 경로 하나를 추가한다.
ROUTES = """
GET /api/main-quiz/lectures/{subject}/{run_id}/entry
GET /api/admin/root-generation/{generation_id}/web-input
POST /api/admin/root-generation/{generation_id}/web-dispatch
PUT /api/admin/root-generation/{generation_id}/web-response
GET /api/admin/root-learning/lectures/{subject}/{run_id}/generation
POST /api/admin/root-learning/lectures/{subject}/{run_id}/generation
GET /api/admin/root-generation/{generation_id}/input
PUT /api/admin/root-generation/{generation_id}/result
GET /api/admin/preview-prompt
PUT /api/admin/preview-prompt
PUT /api/lectures/{subject}/{run_id}/bank/excluded/{question_id}
GET /api/lectures/{subject}/{run_id}/bank/personal-question-slides
GET /api/lectures/{subject}/{run_id}/bank/catalog
GET /api/lectures/{subject}/{run_id}/bank/catalog/{question_id}
POST /api/lectures/{subject}/{run_id}/bank/prepare-buffer
POST /api/lectures/{subject}/{run_id}/bank/personal-questions
DELETE /api/lectures/{subject}/{run_id}/bank/personal-questions/{question_id}
DELETE /api/admin/lectures/{subject}/{run_id}/bank
GET /api/me/study-hidden
PATCH /api/me/study-hidden
PATCH /api/me/preferences
POST /api/me/withdraw
GET /api/me/memo-collection
GET /api/me/notes
POST /api/me/notes
GET /api/me/notes/{note_id}
PUT /api/me/notes/{note_id}
DELETE /api/me/notes/{note_id}
POST /api/lectures/{subject}/{run_id}/note-reads
DELETE /api/lectures/{subject}/{run_id}/note-reads/last
PUT /api/lectures/{subject}/{run_id}/my-memo
PUT /api/lectures/{subject}/{run_id}/bank/questions/{question_id}/priority
PUT /api/lectures/{subject}/{run_id}/bank/questions/{question_id}/suspension
POST /api/bank/batch/next
POST /api/bank/batch/undo
POST /api/bank/batch/session/end
POST /api/lectures/{subject}/{run_id}/bank/options
POST /api/admin/lectures/{subject}/{run_id}/bank/audit
POST /api/admin/lectures/{subject}/{run_id}/bank/runner-audit
PUT /api/admin/lectures/{subject}/{run_id}/bank-generated-response
GET /api/admin/bank-review
PUT /api/admin/lectures/{subject}/{run_id}/bank/cards/{question_id}
POST /api/lectures/{subject}/{run_id}/bank/prepare
POST /api/lectures/{subject}/{run_id}/bank/prepare-next
PUT /api/lectures/{subject}/{run_id}/my-review
GET /api/study-plan
POST /api/lectures/{subject}/{run_id}/prequiz/slides
POST /api/lectures/{subject}/{run_id}/mainquiz/slides
POST /api/lectures/{subject}/{run_id}/prequiz/check
DELETE /api/admin/lectures/{subject}/{run_id}/cards/{kind}/{item_id}
DELETE /api/admin/notices/{notice_id}
DELETE /api/lectures/{subject}/{run_id}/mainquiz/attempts
DELETE /api/lectures/{subject}/{run_id}/prequiz/attempts
DELETE /api/spotter/comments/{comment_id}
GET /api/admin/bank-feedback
GET /api/admin/bank-feedback/count
GET /api/admin/card-edits
GET /api/admin/card-review
GET /api/admin/card-review/count
GET /api/admin/feedback
GET /api/admin/feedback/{feedback_id}/screenshots/{index}
GET /api/admin/lectures/{subject}/{run_id}/bank
GET /api/admin/lectures/{subject}/{run_id}/bank-response
GET /api/admin/lectures/{subject}/{run_id}/bank/shared-source
GET /api/admin/quiz-publication/sources
GET /api/timetable/quiz-publication
GET /api/admin/lectures/{subject}/{run_id}/bank/source-context
GET /api/admin/lectures/{subject}/{run_id}/cards/{kind}
GET /api/admin/lectures/{subject}/{run_id}/prequiz-job
GET /api/admin/overview
GET /api/admin/prequiz-jobs
GET /api/admin/previews
GET /api/admin/timetable-events
GET /api/admin/usage
GET /api/admin/usage/{user_id}
GET /api/admin/usage/{user_id}/timeline
GET /api/admin/users
PUT /api/admin/users/{user_id}/operator
GET /api/admin/cohorts
POST /api/admin/cohorts
PUT /api/admin/cohorts/{cohort_id}
POST /api/admin/cohorts/{cohort_id}/runner-token
PUT /api/admin/cohorts/{cohort_id}/auto-main-quiz
GET /api/cohorts
PUT /api/me/cohort
PUT /api/me/name
GET /api/bundles/decks
GET /api/bundles/decks/{subject}/{run_id}/{kind}
GET /api/health
GET /api/lectures/{subject}/{run_id}
GET /api/lectures/{subject}/{run_id}/bank
GET /api/lectures/{subject}/{run_id}/bank/anki
GET /api/lectures/{subject}/{run_id}/deck-job
GET /api/lectures/{subject}/{run_id}/files/{asset_id}
GET /api/lectures/{subject}/{run_id}/mainquiz
GET /api/lectures/{subject}/{run_id}/prequiz
GET /api/local-storage/{object_key}
GET /api/me
GET /api/me/preview-prompt
GET /api/me/review-prompt
GET /api/me/shortcuts
GET /api/me/preferences
GET /api/notices
GET /api/spotter/admin/reports
GET /api/spotter/admin/subjects/{subject}/manifest
GET /api/spotter/db
GET /api/spotter/flagged
GET /api/spotter/reports/mine
GET /api/spotter/state
GET /api/spotter/subjects/{subject}/db
GET /api/spotter/threads
GET /api/spotter/threads/{kind}/{subject}
GET /api/timetable
POST /api/timetable/study-progress
PATCH /api/spotter/admin/reports/{report_id}
PATCH /api/admin/feedback/{feedback_id}
PATCH /api/spotter/admin/threads/{kind}/{subject}
POST /api/admin/lectures
POST /api/admin/lectures/{subject}/{run_id}/prequiz-job
POST /api/admin/lectures/{subject}/{run_id}/uploads
POST /api/admin/lectures/{subject}/{run_id}/uploads/complete
POST /api/admin/notices
POST /api/admin/prequiz-jobs/claim
POST /api/admin/prequiz-jobs/{job_id}/cancel
POST /api/admin/prequiz-jobs/{job_id}/choose
POST /api/admin/prequiz-jobs/{job_id}/move
POST /api/bundles/grabs
POST /api/lectures/{subject}/{run_id}/bank/feedback
GET /api/lectures/{subject}/{run_id}/bank/questions/{question_id}/personal
PUT /api/lectures/{subject}/{run_id}/bank/questions/{question_id}/personal
POST /api/lectures/{subject}/{run_id}/bank/next
POST /api/lectures/{subject}/{run_id}/bank/rate
POST /api/lectures/{subject}/{run_id}/bank/undo
POST /api/lectures/{subject}/{run_id}/bank/reveal
POST /api/lectures/{subject}/{run_id}/bank/session/end
POST /api/lectures/{subject}/{run_id}/bank/session/start
POST /api/lectures/{subject}/{run_id}/mainquiz/grade
POST /api/lectures/{subject}/{run_id}/mainquiz/reveal
POST /api/lectures/{subject}/{run_id}/mainquiz/undo
POST /api/lectures/{subject}/{run_id}/prequiz/grade
POST /api/lectures/{subject}/{run_id}/prequiz/reveal
POST /api/lectures/{subject}/{run_id}/prequiz/undo
POST /api/lectures/{subject}/{run_id}/preview-open
POST /api/spotter/admin/reports/{question_id}/close
POST /api/spotter/admin/subjects/{subject}/db/refresh
POST /api/spotter/admin/subjects/{subject}/uploads
POST /api/spotter/finish
POST /api/feedback
POST /api/feedback/prequiz
POST /api/spotter/images/sign
POST /api/spotter/reports
POST /api/spotter/state/merge
POST /api/spotter/subjects/{subject}/images/sign
POST /api/spotter/threads/{kind}/{subject}/comments
PUT /api/admin/bank-feedback
PUT /api/admin/course-aliases
PUT /api/admin/lectures/{subject}/{run_id}/bank
PUT /api/admin/lectures/{subject}/{run_id}/bank-response
PUT /api/admin/lectures/{subject}/{run_id}/bank-shared-response
PUT /api/admin/quiz-publication/check
PUT /api/admin/lectures/{subject}/{run_id}/bank/open
PUT /api/admin/lectures/{subject}/{run_id}/bank/links
PUT /api/admin/lectures/{subject}/{run_id}/cards/{kind}/{item_id}
PUT /api/admin/lectures/{subject}/{run_id}/main-items
PUT /api/admin/lectures/{subject}/{run_id}/match
PUT /api/admin/lectures/{subject}/{run_id}/pre-items
PUT /api/admin/lectures/{subject}/{run_id}/preview
PUT /api/admin/lectures/{subject}/{run_id}/run-meta/{quiz_kind}
PUT /api/admin/lectures/{subject}/{run_id}/waive
PUT /api/admin/notices/{notice_id}
PUT /api/admin/prequiz-jobs/{job_id}
PUT /api/admin/users/{user_id}/approval
PUT /api/lectures/{subject}/{run_id}/my-preview
PUT /api/local-storage/{object_key}
PUT /api/me/preview-prompt
PUT /api/me/review-prompt
PUT /api/me/shortcuts
"""


def current() -> list[str]:
    spec = app.openapi()
    rows = [f"{method.upper()} {path}"
            for path, ops in spec["paths"].items() for method in ops]
    return sorted(rows)


def main() -> None:
    check_bank_schema_identity()
    # 2026-11-13: jokbo — 강의(시간표 칸)별 족보 풀이 읽기·러너 업로드(routes/jokbo.py, 문서는 R2).
    # 2026-11-14: 오답노트 — 푼 결과·상중하 표시(jokbo_mark 표), 강의를 가리지 않는 오답노트.
    # 2026-11-14: 족보 회독 — 끝 화면에 닿으면 1회독(jokbo_round 표).
    # 2026-11-18: 족보 모아풀기 — 여러 시간표 칸의 족보 요약(읽기).
    # 2026-11-24: 족보 풀이 Z로 고른 답 취소 — answer가 준 before로 jokbo_mark 한 줄을 돌린다.
    # 2026-12-02: 족보 이어풀기 폰↔웹 — 끝나지 않은 판 읽기·저장·지우기(jokbo_run 표).
    # 2026-12-03: 족보 내 메모·별표(jokbo_note 표) — 읽기, 메모 쓰기, 별표 붙이기·떼기.
    # 2026-12-10: 족보 문항 사이트 교정(jokbo_item_fix 표) — 관리자가 발문·선지·답·해설을 고치고 되돌린다.
    jokbo_routes = """GET /api/jokbo/events/{event_id}
GET /api/jokbo/events/{event_id}/summary
POST /api/jokbo/summaries
GET /api/jokbo/marks
GET /api/jokbo/wrong-notes
POST /api/jokbo/events/{event_id}/items/{item_id}/answer
POST /api/jokbo/events/{event_id}/items/{item_id}/answer/undo
PUT /api/jokbo/events/{event_id}/items/{item_id}/mark
GET /api/jokbo/notes
PUT /api/jokbo/events/{event_id}/items/{item_id}/memo
PUT /api/jokbo/events/{event_id}/items/{item_id}/star
POST /api/jokbo/events/{event_id}/rounds
GET /api/jokbo/run
PUT /api/jokbo/run
DELETE /api/jokbo/run
PUT /api/admin/jokbo/events/{event_id}
GET /api/admin/jokbo/figures/{name}
PUT /api/admin/jokbo/figures/{name}
PUT /api/admin/jokbo/events/{event_id}/items/{item_id}/fix
DELETE /api/admin/jokbo/events/{event_id}/items/{item_id}/fix"""
    # 2026-11-23: root-learning questions·questions/{question_id}/detail — 강의 문항 전체 보기(읽기 전용).
    # 2026-11-18: root-learning lectures/{subject}/{run_id}/mix·mix-sessions — 모아풀기 시작 화면 선택지(root_session state.mix).
    # 2026-11-15: root-learning mine·mine-draft·memo — 내 문제(추가·복사 후 수정)와 뒷면 메모(root_event kind='mine'·'memo').
    # 2026-11-13: root-learning/optional — Optional 계산 제외(계정 단위, root_event kind='optional').
    # 2026-11-12: root-learning lectures/{subject}/{run_id}/focus — 오늘 학습 중요도 필터(root_event kind='focus').
    # 2026-11-09: root-learning questions/{question_id}/tier — 풀이 중 「내 중요도」(root_event kind='tier').
    # 2026-12-08: root-learning wrong-notes — Main-Quiz 오답노트(마지막 평가 Again, 읽기 전용 계산)와 빼기·다시 담기(root_event kind='wrongnote', 표 추가 없음).
    # 2026-12-08: root-learning questions/{question_id}/star — 복습 퀴즈 별표(root_event kind='star', 표 추가 없음). 오답노트 퀴즈 탭이 별표 문항도 싣는다.
    # 2026-11-08: root-learning questions/{question_id}/personal — 문제 수정·제보(기존 bank_personal_edit·bank_feedback 재사용).
    # 2026-11-08: root-learning sessions/{session_id}/prepare is a read-only look-ahead so answers draw at once.
    # 2026-11-07: root-learning sources/{source_id} streams the reference PDF for PDF.js (R2 has no CORS rule).
    # 2026-11-03: versioned connection learning and explicit admin publication.
    connection_routes = '''GET /api/lectures/{subject}/{run_id}/connections
GET /api/lectures/{subject}/{run_id}/connections/{revision}
POST /api/lectures/{subject}/{run_id}/connections/{revision}/actions
POST /api/admin/lectures/{subject}/{run_id}/connections
PUT /api/admin/lectures/{subject}/{run_id}/connections/{revision}/publication'''
    root_routes = """GET /api/root-learning
GET /api/root-learning/lectures/{subject}/{run_id}
GET /api/admin/root-learning/lectures/{subject}/{run_id}
POST /api/admin/root-learning/lectures/{subject}/{run_id}
PUT /api/admin/root-learning/lectures/{subject}/{run_id}/publication
POST /api/root-learning/lectures/{subject}/{run_id}/sessions
POST /api/root-learning/lectures/{subject}/{run_id}/map
GET /api/root-learning/sessions/{session_id}
GET /api/root-learning/sessions/{session_id}/prepare
POST /api/root-learning/sessions/{session_id}/events
GET /api/root-learning/sessions/{session_id}/map
GET /api/root-learning/lectures/{subject}/{run_id}/sources/{source_id}
GET /api/root-learning/lectures/{subject}/{run_id}/questions/{question_id}/personal
PUT /api/root-learning/lectures/{subject}/{run_id}/questions/{question_id}/personal
PUT /api/root-learning/lectures/{subject}/{run_id}/questions/{question_id}/tier
GET /api/root-learning/lectures/{subject}/{run_id}/questions/{question_id}/mine-draft
PUT /api/root-learning/lectures/{subject}/{run_id}/questions/{question_id}/memo
POST /api/root-learning/lectures/{subject}/{run_id}/mine
PUT /api/root-learning/lectures/{subject}/{run_id}/mine/{mine_id}
PUT /api/root-learning/lectures/{subject}/{run_id}/focus
GET /api/root-learning/lectures/{subject}/{run_id}/mix
POST /api/root-learning/lectures/{subject}/{run_id}/mix-sessions
GET /api/root-learning/optional
PUT /api/root-learning/optional
GET /api/root-learning/lectures/{subject}/{run_id}/questions
GET /api/root-learning/lectures/{subject}/{run_id}/questions/{question_id}/detail
GET /api/root-learning/wrong-notes
PUT /api/root-learning/lectures/{subject}/{run_id}/questions/{question_id}/wrong-note
PUT /api/root-learning/lectures/{subject}/{run_id}/questions/{question_id}/star"""
    want = sorted(line for line in (ROUTES + '\n' + connection_routes + '\n' + root_routes + '\n' + jokbo_routes).strip().split("\n") if line)
    got = current()
    missing = [r for r in want if r not in got]
    extra = [r for r in got if r not in want]

    print(f"경로 {len(got)}개")
    ok = not missing and not extra
    print(f"  {'PASS' if ok else 'FAIL'}  목록이 그대로다")
    for r in missing:
        print(f"        사라짐: {r}")
    for r in extra:
        print(f"        새로 생김: {r}")

    if not ok:
        print("\n실패 1")
        raise SystemExit(1)
    print("\n모두 통과")


if __name__ == "__main__":
    main()
