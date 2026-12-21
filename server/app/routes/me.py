"""내가 누구인가. 로그인 직후 화면이 무엇을 그릴지 정하는 값이다.

승인 게이트(`require_approved_user`)를 지나지 **않는다.** 승인 대기 중인
사람도 자기 상태는 알아야 "승인을 기다려 주세요"를 볼 수 있기 때문이다.
"""

from __future__ import annotations

import re
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import CurrentUser, get_current_user, require_approved_user
from app.database import get_db
from app.models import Cohort, Profile, UserPreferences, UserShortcuts
from app.models.accounts import NAME_MAX
from app.models.base import _now
from app.withdrawal import WithdrawalBlocked, withdraw

router = APIRouter()


@router.get("/me")
def read_me(user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    cohort = db.get(Cohort, user.cohort) if user.cohort else None
    return {
        "id": user.id,
        "email": user.email,
        # 본인이 적은 이름. 빈 문자열이면 아직 안 적었다. 본인과 관리 화면의 계정 목록에만 나간다.
        "name": db.scalar(select(Profile.name).where(Profile.id == user.id)) or "",
        # isAdmin은 플랫폼 관리자다(학번을 가로지르는 것). Spotter 화면도 이 값을 읽으므로 뜻을 넓히지 않는다.
        # 화면의 「관리」는 canManage를 본다 — 플랫폼 관리자와 내 학번의 운영자가 참이다.
        "isAdmin": user.is_admin,
        "canManage": user.manages,
        "isApproved": user.is_approved,
        # 학번. 안 골랐으면 null이고 그때는 어느 학번의 강의도 안 보인다.
        "cohort": {"id": cohort.id, "label": cohort.label or cohort.id} if cohort else None,
        # 학번이 둘 이상인가. 하나뿐인 동안 화면은 학번 고르기·학번 이름·학번 관리를 그리지 않는다.
        "multiCohort": (db.scalar(select(func.count()).select_from(Cohort)) or 0) > 1,
    }


class NameIn(BaseModel):
    name: str


@router.put("/me/name")
def write_name(
    payload: NameIn,
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """내 이름을 적거나 고친다(2026-12-17-signup-name). 운영자가 가입 승인 때 누구인지 알아보는 데 쓴다.

    승인 문을 지나지 **않는다** — 이름은 승인을 기다리는 화면에서 적는다.
    앞뒤 공백을 떼고 사이 공백은 한 칸으로 줄인다. 비우는 것은 받지 않는다(지우는 길은 탈퇴다)."""
    raw = payload.name.strip()
    if any(not char.isprintable() for char in raw):
        raise HTTPException(status_code=422, detail="이름에 쓸 수 없는 글자가 있습니다.")
    name = " ".join(raw.split())
    if not name:
        raise HTTPException(status_code=422, detail="이름을 적어 주세요.")
    if len(name) > NAME_MAX:
        raise HTTPException(status_code=422, detail=f"이름은 {NAME_MAX}자까지 적을 수 있습니다.")
    profile = db.get(Profile, user.id)
    if profile is None:
        # 로컬 시험 모드의 고정 계정에는 계정 줄이 없다(`PUT /me/cohort`와 같다). 그 밖에는 로그인이 줄을 세운다.
        profile = Profile(id=user.id, email=user.email, is_admin=user.is_admin, cohort=user.cohort)
        db.add(profile)
    profile.name = name
    db.commit()
    return {"name": name}


class PreviewPromptIn(BaseModel):
    prompt: str


@router.get("/me/preview-prompt")
def read_preview_prompt(
    user: CurrentUser = Depends(require_approved_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """예습을 시작할 때 AI에 보낼 프롬프트.

    빈 문자열이면 "아직 안 고쳤다"는 뜻이고 화면이 기본값을 쓴다. 여기서 기본
    문구를 돌려주지 않는 이유가 그것이다 — 돌려주면 저장한 적 없는 사람도
    그 시점의 문구를 든 것이 되어, 기본이 바뀌어도 안 따라온다.
    """
    profile = db.get(Profile, user.id)
    return {"prompt": profile.preview_prompt if profile else ""}


@router.put("/me/preview-prompt")
def write_preview_prompt(
    payload: PreviewPromptIn,
    user: CurrentUser = Depends(require_approved_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    profile = db.get(Profile, user.id)
    if profile is None:
        profile = Profile(id=user.id, email=user.email)
        db.add(profile)
    # 빈 문자열로 저장하는 것이 곧 "기본값으로 되돌리기"다.
    profile.preview_prompt = payload.prompt.strip()
    db.commit()
    return {"prompt": profile.preview_prompt}


@router.get("/me/review-prompt")
def read_review_prompt(
    user: CurrentUser = Depends(require_approved_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    profile = db.get(Profile, user.id)
    return {"prompt": profile.review_prompt if profile else ""}


@router.put("/me/review-prompt")
def write_review_prompt(
    payload: PreviewPromptIn,
    user: CurrentUser = Depends(require_approved_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    profile = db.get(Profile, user.id)
    if profile is None:
        profile = Profile(id=user.id, email=user.email)
        db.add(profile)
    profile.review_prompt = payload.prompt.strip()
    db.commit()
    return {"prompt": profile.review_prompt}


# ── 풀이 화면 단축키 (2026-12-03, docs/changes/2026-12-03-custom-shortcuts) ──────────────
# 계정마다 한 줄. 기본값에서 바꾼 행동만 {행동 ID: [키, …]}로 받는다(빈 목록 = 키 없음).
# 행동 목록·Phase·「같은 Phase에서 같은 키 금지」는 화면(web/src/shortcuts)이 판정한다 —
# 서버가 행동 표를 따로 들면 화면에 행동을 더할 때마다 두 곳이 어긋난다. 여기서는 모양과 크기만 본다.
SHORTCUT_ACTIONS_MAX = 200
SHORTCUT_KEYS_MAX = 8
_SHORTCUT_ACTION = re.compile(r"[A-Za-z][A-Za-z0-9]*(\.[A-Za-z0-9]+){1,3}")
# 키 이름: Space·Enter·ArrowLeft·F5 같은 이름이나 글자 하나, 앞에 Ctrl+·Alt+·Shift+·Meta+.
_SHORTCUT_KEY = re.compile(r"(?:(?:Ctrl|Alt|Shift|Meta)\+){0,4}(?:[A-Za-z][A-Za-z0-9]{1,15}|[!-~])")


class ShortcutsIn(BaseModel):
    bindings: dict[str, list[str]]


def _checked_shortcuts(bindings: dict[str, list[str]]) -> dict[str, list[str]]:
    if len(bindings) > SHORTCUT_ACTIONS_MAX:
        raise HTTPException(status_code=422, detail="단축키 설정이 너무 큽니다.")
    for action, keys in bindings.items():
        if len(action) > 64 or not _SHORTCUT_ACTION.fullmatch(action):
            raise HTTPException(status_code=422, detail="알 수 없는 모양의 행동 이름입니다.")
        if len(keys) > SHORTCUT_KEYS_MAX:
            raise HTTPException(status_code=422, detail=f"행동 하나에 키는 {SHORTCUT_KEYS_MAX}개까지 지정할 수 있습니다.")
        if len(set(keys)) != len(keys):
            raise HTTPException(status_code=422, detail="한 행동에 같은 키가 두 번 들어 있습니다.")
        if not all(_SHORTCUT_KEY.fullmatch(key) for key in keys):
            raise HTTPException(status_code=422, detail="알 수 없는 모양의 키 이름입니다.")
    return bindings


@router.get("/me/shortcuts")
def read_shortcuts(
    user: CurrentUser = Depends(require_approved_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """내가 바꾼 단축키. 한 번도 안 바꿨으면 빈 dict이고 화면이 기본값을 쓴다."""
    row = db.get(UserShortcuts, user.id)
    return {"bindings": row.bindings if row else {}}


@router.put("/me/shortcuts")
def write_shortcuts(
    payload: ShortcutsIn,
    user: CurrentUser = Depends(require_approved_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """바꾼 것 전체를 통째로 바꿔 쓴다. 빈 dict로 저장하는 것이 곧 「모두 기본값으로」다."""
    bindings = _checked_shortcuts(payload.bindings)
    row = db.get(UserShortcuts, user.id)
    if row is None:
        row = UserShortcuts(user_id=user.id, bindings=bindings)
        db.add(row)
    else:
        row.bindings = bindings
        row.updated_at = _now()
    db.commit()
    return {"bindings": row.bindings}


# ── 화면 스위치·보기 선택 (2026-12-08, docs/changes/2026-12-08-account-switches) ──────────
# 계정마다 한 줄. 한 번이라도 누른 것만 {키: 값}으로 든다(켜짐/꺼짐은 "1"/"0").
# 키 목록·허용값·기본값은 화면(web/src/preferences.ts)이 정한다 — 서버가 표를 따로 들면 스위치를 더할 때마다
# 두 곳이 어긋난다. 여기서는 모양과 크기만 본다.
PREFERENCE_KEYS_MAX = 300
_PREFERENCE_KEY = re.compile(r"[A-Za-z][A-Za-z0-9:._-]{0,63}")
_PREFERENCE_VALUE = re.compile(r"[A-Za-z0-9:._-]{1,64}")


class PreferencesIn(BaseModel):
    # None은 「이 키를 지운다」(기본값으로)이다.
    values: dict[str, str | None]


@router.get("/me/preferences")
def read_preferences(
    user: CurrentUser = Depends(require_approved_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """내가 누른 스위치 값. 한 번도 안 눌렀으면 빈 dict이고 화면이 기본값을 쓴다."""
    row = db.get(UserPreferences, user.id)
    return {"values": row.prefs if row else {}}


@router.patch("/me/preferences")
def write_preferences(
    payload: PreferencesIn,
    user: CurrentUser = Depends(require_approved_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """보낸 키만 바꾼다. 스위치 하나를 누를 때마다 그 키만 오므로 다른 탭·기기가 바꾼 값을 덮지 않는다."""
    for key, value in payload.values.items():
        if not _PREFERENCE_KEY.fullmatch(key):
            raise HTTPException(status_code=422, detail="알 수 없는 모양의 설정 이름입니다.")
        if value is not None and not _PREFERENCE_VALUE.fullmatch(value):
            raise HTTPException(status_code=422, detail="알 수 없는 모양의 설정 값입니다.")
    row = db.get(UserPreferences, user.id)
    merged = dict(row.prefs) if row else {}
    for key, value in payload.values.items():
        if value is None:
            merged.pop(key, None)
        else:
            merged[key] = value
    if len(merged) > PREFERENCE_KEYS_MAX:
        raise HTTPException(status_code=422, detail="설정이 너무 많습니다.")
    if row is None:
        if merged:
            row = UserPreferences(user_id=user.id, prefs=merged)
            db.add(row)
    else:
        row.prefs = merged
        row.updated_at = _now()
    db.commit()
    return {"values": merged}


class WithdrawIn(BaseModel):
    # 잘못 부른 요청을 막는 확인 값. 지금 로그인한 계정의 이메일과 같아야 한다.
    email: str


@router.post("/me/withdraw")
def withdraw_me(
    payload: WithdrawIn,
    user: CurrentUser = Depends(require_approved_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """StudyEZ 회원 탈퇴(app/withdrawal.py). 로그인 계정과 땡시는 남고, StudyEZ 기록은 익명으로 남는다."""
    if payload.email.strip().lower() != (user.email or "").strip().lower():
        raise HTTPException(status_code=422, detail="확인 이메일이 계정과 다릅니다.")
    try:
        withdraw(db, user.id, user.email)
    except WithdrawalBlocked as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    db.commit()
    return {"ok": True}
