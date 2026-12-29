"""Supabase가 로그인시키고 우리는 검증만 한다.

비밀번호 해시도, 재설정 메일도, 세션 회전도 만들지 않는다. 여기 있는 것은 토큰
검증과 「누가 어느 앱에 들어갈 수 있나」 둘뿐이다.

문은 **앱마다 다르다**(`require_app`). 전에는 `profile.is_approved` 불리언
하나가 그 일을 했고, 이름은 전역인데 뜻은 Study_EZ 전용이었다.
"""

from __future__ import annotations

import secrets
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import lru_cache

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient
from sqlalchemy import select
from sqlalchemy.orm import Session, load_only

from app import cohorts, signup
from app.config import get_settings
from app.database import get_db
from app.models import (
    APP_POLICY,
    APP_STUDYEZ,
    FIRST_COHORT,
    POLICY_AUTO,
    ROLE_ADMIN,
    ROLE_MEMBER,
    AppGrant,
    Profile,
)

bearer_scheme = HTTPBearer(auto_error=False)

LOCAL_TEST_USER_ID = "00000000-0000-0000-0000-000000000001"
LOCAL_TEST_EMAIL = "local-test@studyez.local"


@dataclass
class CurrentUser:
    """지금 요청을 보낸 사람.

    `apps`는 이 사람이 들어갈 수 있는 앱과 그 안에서의 역할이다(`app_grant`).
    `is_admin`은 그것과 별개인 **플랫폼** 관리자다 — 앱을 더해도 안 갈라진다.

    `frozen`을 뗀 것은 `require_app`이 자동 정책 앱의 권한을 그 자리에서
    발급하고 `apps`에 반영하기 때문이다.

    `cohort`는 이 사람의 학번이다. 로그인한 사람은 `get_current_user`가 계정의 값을 그대로 싣는다
    (안 골랐으면 None이고 아무 강의도 안 보인다). 기본값이 첫 학번인 것은 학번이 생기기 전에
    쓰인 코드·검사가 이 객체를 직접 만들기 때문이다 — 로그인 경로는 기본값에 기대지 않는다.

    `operates`는 **지금 학번의 운영자**인가다. 운영자는 자기 학번의 관리 화면을 쓴다(`manages`).
    `is_admin`의 뜻은 그대로 플랫폼 관리자다 — 운영자에게 열 자리만 `manages`를 묻게 했으므로,
    빠뜨린 자리는 운영자에게 닫힌 채로 남는다(열린 채로 새지 않는다).
    """

    id: str
    email: str
    is_admin: bool
    apps: dict[str, str] = field(default_factory=dict)
    cohort: str | None = FIRST_COHORT
    operates: bool = False
    # 이름이나 학번이 비었나(2026-12-30-require-name-cohort). 로그인 경로만 채운다 — 직접 만든 객체는 채운 것으로 본다.
    incomplete: bool = False

    @property
    def manages(self) -> bool:
        """지금 학번의 강의·사람·일감을 관리할 수 있나. 플랫폼 관리자이거나 이 학번의 운영자다."""
        return self.is_admin or self.operates

    @property
    def is_approved(self) -> bool:
        """Study_EZ를 볼 수 있나. **옛 이름이다.**

        `profile.is_approved` 불리언이 하던 일이 `app_grant`로 옮겨 갔지만,
        이 이름을 부르는 자리(`/api/me`, `require_approved_user`, 관리자 화면)가
        여럿이라 뜻을 그대로 둔 채 계산으로 바꿨다.
        """
        return APP_STUDYEZ in self.apps


@lru_cache(maxsize=1)
def _jwk_client() -> PyJWKClient:
    return PyJWKClient(get_settings().supabase_jwks_url, cache_jwk_set=True, lifespan=300)


def _decode(token: str) -> dict:
    settings = get_settings()
    common = {
        "audience": settings.supabase_jwt_audience,
        "issuer": settings.supabase_issuer,
        "options": {"require": ["exp", "sub"]},
    }
    if settings.supabase_jwt_secret:
        return jwt.decode(token, settings.supabase_jwt_secret, algorithms=["HS256"], **common)
    signing_key = _jwk_client().get_signing_key_from_jwt(token)
    return jwt.decode(token, signing_key.key, algorithms=["RS256", "ES256"], **common)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> CurrentUser:
    settings = get_settings()
    if settings.local_test_mode:
        if credentials is None or credentials.credentials != "local-test-token":
            raise HTTPException(status_code=401, detail="로컬 테스트 토큰이 필요합니다.")
        # 고정 계정이 학번을 한 번 바꿨으면(계정 줄이 생긴다) 거기 적힌 학번으로 본다.
        # 로컬에서 두 학번을 화면으로 오가 보는 길이다(docs/cohorts.md). 줄이 없으면 첫 학번 그대로다.
        chosen = db.scalar(select(Profile.cohort).where(Profile.id == LOCAL_TEST_USER_ID)) or FIRST_COHORT
        cohorts.enter(db, chosen)
        return CurrentUser(
            id=LOCAL_TEST_USER_ID,
            email=LOCAL_TEST_EMAIL,
            is_admin=True,
            apps=dict.fromkeys(APP_POLICY, ROLE_ADMIN),
            cohort=chosen,
        )

    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="로그인이 필요합니다.")

    try:
        payload = _decode(credentials.credentials)
    except Exception as exc:
        raise HTTPException(status_code=401, detail="로그인 정보가 유효하지 않습니다.") from exc

    user_id = str(payload.get("sub", "")).strip()
    email = str(payload.get("email", "")).strip()
    if not user_id:
        raise HTTPException(status_code=401, detail="로그인 정보가 유효하지 않습니다.")

    profile = db.get(Profile, user_id,
                     options=[load_only(Profile.id, Profile.email, Profile.is_admin, Profile.cohort, Profile.name)])
    if profile is None:
        # 첫 로그인에서만 환경 변수를 본다. 그 뒤로는 DB의 값이 사실이다.
        is_admin = bool(email) and email.lower() in settings.admin_emails
        # 이름과 학번은 가입 폼에서 적은 것(`app/signup.py`). 학번이 없으면 비워 둔다 — 승인하는 사람이 자기 학번으로 들인다.
        # 관리자는 승인해 줄 사람이 없어 첫 학번이다.
        name, chosen = signup.from_token(db, payload)
        profile = Profile(id=user_id, email=email, is_admin=is_admin, name=name,
                          cohort=FIRST_COHORT if is_admin else chosen)
        db.add(profile)
        db.flush()
        if is_admin:
            # 관리자는 스스로를 승인할 사람이 없으므로 자동으로 통과시킨다.
            # 안 그러면 첫 배포에서 아무도 /admin에 못 들어간다.
            db.add(AppGrant(user_id=user_id, app=APP_STUDYEZ, role=ROLE_ADMIN))
        db.commit()
    elif email and profile.email != email:
        profile.email = email
        db.commit()

    grants = db.execute(select(AppGrant.app, AppGrant.role, AppGrant.cohort).where(AppGrant.user_id == user_id)).all()
    apps = {app: role for app, role, _ in grants}
    # 운영자 역할은 그 역할에 적힌 학번 안에서만 선다. 학번은 본인이 바꿀 수 있어서,
    # 계정의 학번만 보면 옮겨 간 학번의 운영자가 된다. 학번이 안 적힌 admin 역할(옛 줄)은 운영자가 아니다.
    operates = any(app == APP_STUDYEZ and role == ROLE_ADMIN and scope is not None and scope == profile.cohort
                   for app, role, scope in grants)
    cohorts.enter(db, profile.cohort)
    return CurrentUser(id=user_id, email=email, is_admin=profile.is_admin, apps=apps, cohort=profile.cohort,
                       operates=operates, incomplete=not profile.name or not profile.cohort)


def require_app(app: str, role: str | None = None) -> Callable[..., CurrentUser]:
    """이 앱에 들어갈 수 있는가. **형제 앱이 갈리는 유일한 자리다.**

    앱마다 문이 다르다는 것을 여기 한 곳에 모았다(`APP_POLICY`). 자동 정책인
    앱은 처음 들어올 때 권한을 그 자리에서 발급한다 — 「로그인하면 열린다」를
    표에도 남겨서, 나중에 그 사람을 막아야 할 때 지울 줄이 있게 한다.

    수동 정책인 앱은 사람이 `/admin`에서 준다. 가입은 누구나 하지만 강의
    자료는 그것만으로 열리면 안 되기 때문이다.
    """

    def dependency(
        user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db), request: Request = None
    ) -> CurrentUser:
        _enter_cohort(request, db, user)
        granted = user.apps.get(app)
        if granted is None and APP_POLICY.get(app) == POLICY_AUTO:
            db.add(AppGrant(user_id=user.id, app=app, role=ROLE_MEMBER))
            db.commit()
            granted = ROLE_MEMBER
            user.apps[app] = granted
        if granted is None:
            raise HTTPException(
                status_code=403,
                detail={"code": "pending_approval", "message": "승인 대기 중입니다."},
            )
        # 플랫폼 관리자는 앱 안의 역할과 무관하게 지난다. 관리자가 하나뿐이라
        # 앱마다 자기에게 역할을 주게 하는 것은 절차만 늘린다.
        if role == ROLE_ADMIN and granted != ROLE_ADMIN and not user.is_admin:
            raise HTTPException(status_code=403, detail="권한이 없습니다.")
        # 이름·학번을 안 적은 계정은 승인돼 있어도 Study_EZ를 못 쓴다(사용자 2026-12-30 「완전히 강제」).
        # 적는 길(`PUT /api/me/name`·`/api/me/cohort`)과 `/api/me`는 이 문을 지나지 않는다. 형제 앱은 묻지 않는다.
        if app == APP_STUDYEZ and user.incomplete:
            raise HTTPException(
                status_code=403,
                detail={"code": "profile_incomplete", "message": "이름과 학번을 먼저 적어 주세요."},
            )
        return user

    return dependency


# 옛 이름. `lectures`·`prequiz`·`me`가 이것을 부르고 있어서 그대로 둔다 —
# 뜻은 「Study_EZ에 들어갈 수 있는가」로 처음부터 같았다.
require_approved_user = require_app(APP_STUDYEZ)


def _enter_cohort(request: Request | None, db: Session, user: CurrentUser) -> None:
    """이 요청을 그 사람의 학번 안에 둔다(`app/cohorts.py`). 문 셋(`require_app`·`require_admin`·`require_runner`)이 다 부른다.

    `get_current_user`도 같은 일을 하지만, 그것을 갈아 끼운 자리(검사)에서도 걸리도록 문에서 한 번 더 한다.
    플랫폼 관리자도 자기 학번만 본다. 다른 학번은 자기 계정의 학번을 바꿔서 본다.
    `request`는 FastAPI가 채운다. 문을 함수로 직접 부르는 자리(검사)에는 없고, 그때는 학번만 싣는다."""
    cohorts.enter(db, user.cohort)
    cohorts.guard_path(request, db)


def _admin(user: CurrentUser) -> CurrentUser:
    if not user.manages:
        raise HTTPException(status_code=403, detail="관리자만 쓸 수 있습니다.")
    return user


def _platform(user: CurrentUser) -> CurrentUser:
    if not user.is_admin:
        raise HTTPException(status_code=403, detail="플랫폼 관리자만 쓸 수 있습니다.")
    return user


def require_admin(
    user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db), request: Request = None
) -> CurrentUser:
    """자기 학번의 관리. 플랫폼 관리자와 그 학번 운영자가 지난다.

    여기 걸린 경로는 강의 키·시간표 칸으로 읽고 쓰므로 세션의 학번 조건이 범위를 자기 학번으로 묶는다.
    학번으로 안 갈리는 것(전체 설정, 다른 앱, 학번 자체)은 `require_platform_admin`에 건다."""
    _enter_cohort(request, db, user)
    return _admin(user)


def require_platform_admin(
    user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db), request: Request = None
) -> CurrentUser:
    """학번을 가로지르는 일. 운영자는 못 지난다."""
    _enter_cohort(request, db, user)
    return _platform(user)


def require_runner(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
    request: Request = None,
) -> CurrentUser:
    """산출물을 밀어 넣는 쪽. 로컬 러너의 공유 토큰이거나 관리자 세션이다.

    러너는 사람이 아니라 스크립트라서 Supabase 세션이 없다. 사람이 `/admin`
    화면에서 같은 일(예습 링크 입력 등)을 하기도 하므로 두 갈래를 다 받는다.
    """
    settings = get_settings()
    token = credentials.credentials if credentials else ""
    if settings.runner_token and token and secrets.compare_digest(token, settings.runner_token):
        # 환경 변수의 토큰은 첫 학번 러너의 것이다. 러너도 자기 학번 강의만 읽고 쓴다.
        user = CurrentUser(id="runner", email="", is_admin=True, cohort=FIRST_COHORT)
    elif (cohort := cohorts.of_runner_token(db, token)) is not None:
        # 학번마다 발급한 토큰(`cli cohort-token`). 표에는 해시만 있다.
        # 그 학번의 운영자와 같은 힘이다 — 학번을 가로지르는 일(`require_platform_runner`)은 못 한다.
        user = CurrentUser(id="runner", email="", is_admin=False, operates=True, cohort=cohort)
    else:
        user = _admin(get_current_user(credentials, db))
    _enter_cohort(request, db, user)
    return user


def require_platform_runner(user: CurrentUser = Depends(require_runner)) -> CurrentUser:
    """학번으로 안 갈리는 것을 밀어 넣는 쪽(Spotter 자료). 첫 학번 러너의 환경 변수 토큰이나 플랫폼 관리자만 지난다."""
    return _platform(user)
