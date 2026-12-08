"""화면 스위치 값 저장: 계정 격리, 보낸 키만 바꾸기, 지우기, 모양 검사, 승인·로그인."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="studyez-preferences-"))
os.environ.update(ENVIRONMENT="local-test", DATABASE_URL=f"sqlite:///{(_TMP / 'preferences.db').as_posix()}")

from fastapi.testclient import TestClient  # noqa: E402
from app.auth import APP_STUDYEZ, ROLE_MEMBER, CurrentUser, get_current_user  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import UserPreferences  # noqa: E402

PATH = "/api/me/preferences"


def member(name: str) -> CurrentUser:
    return CurrentUser(id=name, email=f"{name}@example.com", is_admin=False, apps={APP_STUDYEZ: ROLE_MEMBER})


def main() -> None:
    Base.metadata.create_all(engine)
    client = TestClient(app)
    user = member("student-a")
    app.dependency_overrides[get_current_user] = lambda: user

    # 한 번도 안 누른 계정은 빈 dict(화면이 기본값을 쓴다)이고 줄을 만들지 않는다.
    assert client.get(PATH).json() == {"values": {}}
    assert client.patch(PATH, json={"values": {}}).json() == {"values": {}}
    assert client.patch(PATH, json={"values": {"studyez-list-detail": None}}).json() == {"values": {}}
    with SessionLocal() as db:
        assert db.get(UserPreferences, "student-a") is None

    # 보낸 키만 바꾼다: 스위치 하나를 눌러도 다른 값은 그대로다.
    assert client.patch(PATH, json={"values": {"studyez:mix-unseen": "1"}}).json() == {"values": {"studyez:mix-unseen": "1"}}
    both = {"studyez:mix-unseen": "1", "studyez:quiz-timer": "off"}
    assert client.patch(PATH, json={"values": {"studyez:quiz-timer": "off"}}).json() == {"values": both}
    assert client.patch(PATH, json={"values": {"studyez:mix-unseen": "0"}}).json() == {"values": {**both, "studyez:mix-unseen": "0"}}
    assert client.get(PATH).json() == {"values": {"studyez:mix-unseen": "0", "studyez:quiz-timer": "off"}}
    with SessionLocal() as db:
        assert db.query(UserPreferences).count() == 1

    # null은 그 키를 지운다(기본값으로).
    assert client.patch(PATH, json={"values": {"studyez:mix-unseen": None}}).json() == {"values": {"studyez:quiz-timer": "off"}}

    # 계정마다 따로다.
    user = member("student-b")
    assert client.get(PATH).json() == {"values": {}}
    assert client.patch(PATH, json={"values": {"studyez:quiz-timer": "on"}}).status_code == 200
    user = member("student-a")
    assert client.get(PATH).json() == {"values": {"studyez:quiz-timer": "off"}}

    # 모양이 틀리면 저장하지 않는다.
    bad = [
        {"values": {"": "1"}},
        {"values": {"has space": "1"}},
        {"values": {"1starts-with-digit": "1"}},
        {"values": {"k" * 65: "1"}},
        {"values": {"studyez:x": ""}},
        {"values": {"studyez:x": "<script>"}},
        {"values": {"studyez:x": "v" * 65}},
        {"values": {"studyez:x": True}},
        {"values": {"studyez:x": 1}},
        {"values": {f"k{i}": "1" for i in range(301)}},
        {"values": ["studyez:x"]},
        {},
    ]
    for body in bad:
        assert client.patch(PATH, json=body).status_code == 422, body
    assert client.get(PATH).json() == {"values": {"studyez:quiz-timer": "off"}}

    user = CurrentUser(id="pending", email="pending@example.com", is_admin=False, apps={})
    assert client.get(PATH).status_code == 403
    assert client.patch(PATH, json={"values": {}}).status_code == 403
    app.dependency_overrides.clear()
    assert client.get(PATH).status_code == 401
    assert client.patch(PATH, json={"values": {}}).status_code == 401
    print("PASS: 스위치 값 저장·보낸 키만 바꾸기·지우기·계정 격리·모양 검사·승인/로그인 검사")


if __name__ == "__main__":
    main()
