"""가입 폼에서 적은 이름·학번을 계정 줄로 옮긴다(2026-12-29-signup-form).

가입은 Supabase가 받고, 확인 메일을 눌러 처음 로그인할 때에야 우리 계정 줄이 선다. 그 사이의 값은
Supabase 계정의 `user_metadata`에 실려 토큰으로 온다 — 메일을 다른 기기에서 열어도 따라온다.

`user_metadata`는 **본인이 마음대로 쓸 수 있는 값**이다. 이름과 희망 학번으로만 쓰고 권한 판정에 쓰지 않는다.
둘 다 로그인한 본인이 `PUT /api/me/name`·`PUT /api/me/cohort`로 정할 수 있는 값이라 새로 열리는 힘은 없다.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.models import Cohort
from app.models.accounts import NAME_MAX


def clean_name(raw: str) -> str:
    """앞뒤 공백을 떼고 사이 공백은 한 칸으로. 못 쓰는 이름이면 ValueError(화면에 보일 문장)."""
    raw = raw.strip()
    if any(not char.isprintable() for char in raw):
        raise ValueError("이름에 쓸 수 없는 글자가 있습니다.")
    name = " ".join(raw.split())
    if not name:
        raise ValueError("이름을 적어 주세요.")
    if len(name) > NAME_MAX:
        raise ValueError(f"이름은 {NAME_MAX}자까지 적을 수 있습니다.")
    return name


def from_token(db: Session, payload: dict[str, Any]) -> tuple[str, str | None]:
    """가입할 때 적은 (이름, 학번). 없거나 못 쓰는 값은 비워 둔다 — 첫 로그인을 막지 않고 승인 대기 화면이 다시 묻는다."""
    given = payload.get("user_metadata")
    if not isinstance(given, dict):
        return "", None
    name, cohort = given.get("name"), given.get("cohort")
    try:
        name = clean_name(name) if isinstance(name, str) else ""
    except ValueError:
        name = ""
    known = isinstance(cohort, str) and cohort and db.get(Cohort, cohort) is not None
    return name, cohort if known else None
