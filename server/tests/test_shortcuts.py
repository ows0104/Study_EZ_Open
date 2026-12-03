"""풀이 화면 단축키 저장: 계정 격리, 통째 교체, 모양 검사, 승인·로그인."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="studyez-shortcuts-"))
os.environ.update(ENVIRONMENT="local-test", DATABASE_URL=f"sqlite:///{(_TMP / 'shortcuts.db').as_posix()}")

from fastapi.testclient import TestClient  # noqa: E402
from app.auth import APP_STUDYEZ, ROLE_MEMBER, CurrentUser, get_current_user  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import UserShortcuts  # noqa: E402

PATH = "/api/me/shortcuts"


def member(name: str) -> CurrentUser:
    return CurrentUser(id=name, email=f"{name}@example.com", is_admin=False, apps={APP_STUDYEZ: ROLE_MEMBER})


def main() -> None:
    Base.metadata.create_all(engine)
    client = TestClient(app)
    user = member("student-a")
    app.dependency_overrides[get_current_user] = lambda: user

    # 한 번도 안 바꾼 계정은 빈 dict(화면이 기본값을 쓴다)이고 줄을 만들지 않는다.
    assert client.get(PATH).json() == {"bindings": {}}
    with SessionLocal() as db:
        assert db.get(UserShortcuts, "student-a") is None

    mine = {"review.reveal": ["Space", "Enter", "F"], "review.exclude": [], "jokbo.star": ["Q", "Shift+1", "Ctrl++"]}
    assert client.put(PATH, json={"bindings": mine}).json() == {"bindings": mine}
    assert client.get(PATH).json() == {"bindings": mine}

    # 통째로 바꿔 쓴다: 빠진 행동은 기본값으로 돌아간다.
    assert client.put(PATH, json={"bindings": {"preview.undo": ["Backspace"]}}).status_code == 200
    assert client.get(PATH).json() == {"bindings": {"preview.undo": ["Backspace"]}}
    with SessionLocal() as db:
        assert db.query(UserShortcuts).count() == 1

    # 계정마다 따로다.
    user = member("student-b")
    assert client.get(PATH).json() == {"bindings": {}}
    assert client.put(PATH, json={"bindings": {"review.undo": ["U"]}}).status_code == 200
    user = member("student-a")
    assert client.get(PATH).json() == {"bindings": {"preview.undo": ["Backspace"]}}

    # 모양이 틀리면 저장하지 않는다.
    bad = [
        {"bindings": {"review.reveal": ["Space", "Space"]}},          # 같은 키 두 번
        {"bindings": {"review.reveal": [""]}},                        # 빈 키
        {"bindings": {"review.reveal": ["<script>alert(1)</script>"]}},
        {"bindings": {"review.reveal": ["Hyper+Z"]}},                 # 모르는 조합 키
        {"bindings": {"review.reveal": ["ㅂ"]}},                       # 자리 이름이 아닌 글자
        {"bindings": {"review.reveal": [str(i) for i in range(9)]}},  # 키 9개
        {"bindings": {"reveal": ["Space"]}},                          # 상황 없는 행동 이름
        {"bindings": {"review reveal": ["Space"]}},
        {"bindings": {f"review.a{i}": [] for i in range(201)}},       # 행동 201개
        {"bindings": {"review.reveal": "Space"}},                     # 목록이 아님
        {"bindings": ["Space"]},
        {},
    ]
    for body in bad:
        assert client.put(PATH, json=body).status_code == 422, body
    assert client.get(PATH).json() == {"bindings": {"preview.undo": ["Backspace"]}}

    # 빈 dict로 저장하는 것이 「모두 기본값으로」다.
    assert client.put(PATH, json={"bindings": {}}).json() == {"bindings": {}}
    assert client.get(PATH).json() == {"bindings": {}}

    user = CurrentUser(id="pending", email="pending@example.com", is_admin=False, apps={})
    assert client.get(PATH).status_code == 403
    assert client.put(PATH, json={"bindings": {}}).status_code == 403
    app.dependency_overrides.clear()
    assert client.get(PATH).status_code == 401
    assert client.put(PATH, json={"bindings": {}}).status_code == 401
    print("PASS: 단축키 저장·통째 교체·계정 격리·모양 검사·초기화·승인/로그인 검사")


if __name__ == "__main__":
    main()
