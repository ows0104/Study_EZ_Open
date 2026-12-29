"""학번을 고르고(본인) 관리하는(관리자) 경로. 설계: docs/changes/2026-12-07-cohort-spaces.

- `GET /api/cohorts`는 로그인 없이도 읽는다. 가입 폼이 학번을 고르게 한다(2026-12-29-signup-form). 나가는 것은 학번 id와 이름뿐이다.
- `PUT /api/me/cohort`는 승인 문을 지나지 않는다. 승인을 기다리는 사람이 자기 학번을 골라야 그 학번 운영자의 목록에 뜬다.
- 학번은 본인이 바꾼다(2026-12-07 결정). 승인은 그대로 따라간다 — 옮겨 간 학번에서 다시 승인받지 않는다.
  이전 학번의 기록은 지우지 않는다. 세션의 학번 조건에 걸려 안 보일 뿐이고 돌아오면 다시 보인다.
- 학번 등록·이름·러너 토큰은 플랫폼 관리자만 한다. 자동 Main-Quiz 스위치는 그 학번의 운영자도 켠다.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import cohorts
from app.auth import CurrentUser, get_current_user, require_admin, require_platform_admin
from app.config import get_settings
from app.database import get_db
from app.file_requests import iso
from app.jobs.queue import runner_name_of
from app.models import APP_STUDYEZ, ROLE_ADMIN, AppGrant, Cohort, Profile, RunnerBeat

router = APIRouter()
admin_router = APIRouter()


def _refuse(error: cohorts.CohortError) -> HTTPException:
    return HTTPException(status_code=400, detail=str(error))


@router.get("/cohorts")
def list_cohorts(db: Session = Depends(get_db)) -> list[dict[str, str]]:
    """고를 수 있는 학번. 이름뿐이다 — 학번 안의 것은 그 학번에 들어가야 보인다."""
    return [{"id": row.id, "label": row.label or row.id} for row in cohorts.listed(db)]


class CohortChoice(BaseModel):
    cohort: str = Field(min_length=1, max_length=16)


@router.put("/me/cohort")
def choose_cohort(
    payload: CohortChoice,
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """내 학번을 고르거나 바꾼다. 다음 요청부터 그 학번의 강의·기록만 보인다."""
    chosen = db.get(Cohort, payload.cohort)
    if chosen is None:
        raise HTTPException(status_code=404, detail="없는 학번입니다.")
    profile = db.get(Profile, user.id)
    if profile is None:
        if not get_settings().local_test_mode:
            raise HTTPException(status_code=409, detail="이 계정은 학번을 바꿀 수 없습니다.")
        # 로컬 시험 모드의 고정 계정에는 계정 줄이 없다. 처음 바꿀 때 세운다 — 그 뒤로 문이 이 줄의 학번을 읽는다.
        profile = Profile(id=user.id, email=user.email, is_admin=True)
        db.add(profile)
    profile.cohort = chosen.id
    db.commit()
    return {"cohort": {"id": chosen.id, "label": chosen.label or chosen.id}}


@admin_router.get("/cohorts")
def admin_cohorts(user: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    """학번마다 한 줄. 플랫폼 관리자는 전부, 운영자는 자기 학번만 본다."""
    rows = [row for row in cohorts.listed(db) if user.is_admin or row.id == user.cohort]
    people = dict(db.execute(select(Profile.cohort, func.count()).group_by(Profile.cohort)).all())
    operators: dict[str, list[str]] = {}
    for email, scope in db.execute(
        select(Profile.email, AppGrant.cohort)
        .join(AppGrant, AppGrant.user_id == Profile.id)
        .where(AppGrant.app == APP_STUDYEZ, AppGrant.role == ROLE_ADMIN, AppGrant.cohort.is_not(None),
               AppGrant.cohort == Profile.cohort)
    ):
        operators.setdefault(scope, []).append(email)
    beats = {beat.name: beat for beat in db.scalars(select(RunnerBeat))}
    out = []
    for row in rows:
        beat = beats.get(runner_name_of(row.id))
        out.append({
            "id": row.id,
            "label": row.label or row.id,
            "mine": row.id == user.cohort,
            "people": people.get(row.id, 0),
            "operators": sorted(operators.get(row.id, [])),
            "autoMainQuiz": cohorts.auto_main_quiz(db, row.id),
            # 첫 학번의 러너는 서버 환경 변수의 토큰을 쓴다. 여기서 내는 토큰은 그 밖의 학번 것이다.
            "runnerToken": "environment" if cohorts.inherits(row.id) else ("issued" if row.runner_token_hash else "none"),
            "runnerSeenAt": iso(beat.last_seen) if beat and beat.last_seen else None,
        })
    return out


class CohortIn(BaseModel):
    id: str = Field(min_length=1, max_length=16)
    label: str = Field(default="", max_length=64)


@admin_router.post("/cohorts")
def add_cohort(
    payload: CohortIn,
    _: CurrentUser = Depends(require_platform_admin),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """학번을 새로 연다. 자동 Main-Quiz는 꺼진 채이고 시간표·러너 토큰·운영자는 따로 넣는다."""
    try:
        row = cohorts.register(db, payload.id.strip(), payload.label)
    except cohorts.CohortError as error:
        raise _refuse(error) from error
    db.commit()
    return {"id": row.id, "label": row.label}


class CohortLabel(BaseModel):
    label: str = Field(min_length=1, max_length=64)


@admin_router.put("/cohorts/{cohort_id}")
def rename_cohort(
    cohort_id: str,
    payload: CohortLabel,
    _: CurrentUser = Depends(require_platform_admin),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """화면에 보이는 이름만 바꾼다. 키는 시간표 칸 id와 저장소 키에 박혀 있어 못 바꾼다."""
    try:
        row = cohorts.rename(db, cohort_id, payload.label)
    except cohorts.CohortError as error:
        raise _refuse(error) from error
    db.commit()
    return {"id": row.id, "label": row.label}


@admin_router.post("/cohorts/{cohort_id}/runner-token")
def issue_runner_token(
    cohort_id: str,
    _: CurrentUser = Depends(require_platform_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """그 학번의 러너 토큰을 새로 낸다. **값은 이 응답에서 한 번만 나간다**(표에는 해시뿐이다). 앞의 토큰은 죽는다."""
    if cohorts.inherits(cohort_id):
        raise HTTPException(status_code=400, detail="첫 학번의 러너는 서버 환경 변수의 토큰을 씁니다.")
    try:
        token, replaced = cohorts.issue_runner_token(db, cohort_id)
    except cohorts.CohortError as error:
        raise _refuse(error) from error
    db.commit()
    return {"id": cohort_id, "token": token, "replaced": replaced}


class Switch(BaseModel):
    on: bool


@admin_router.put("/cohorts/{cohort_id}/auto-main-quiz")
def set_auto_main_quiz(
    cohort_id: str,
    payload: Switch,
    user: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """새 필기가 올라오면 Main-Quiz 출제를 스스로 요청할지. 그 학번의 운영자가 정한다."""
    if not user.is_admin and cohort_id != user.cohort:
        raise HTTPException(status_code=404, detail="없는 학번입니다.")
    try:
        row = cohorts.set_auto_main_quiz(db, cohort_id, payload.on)
    except cohorts.CohortError as error:
        raise _refuse(error) from error
    db.commit()
    return {"id": row.id, "autoMainQuiz": row.auto_main_quiz}
