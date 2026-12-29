"""학번 프로필. **runs 폴더 하나에 러너 하나, 러너 하나에 학번 하나**(docs/changes/2026-12-07-cohort-spaces).

`<runs>/runner-profile.json`이 있으면 그 runs 폴더로 도는 러너·명령·창은 그 학번의 것이다.
없으면 지금까지와 같다(첫 학번: `~/SynologyDrive`, `server/.env`의 토큰, 기본 시간표).

    {
      "cohort": "b2",                          학번 키(서버의 cohort.id)
      "label": "본과 26학번",                   창 제목에 붙는 이름
      "root": "D:/b2/자료",                     자료 최상위 폴더(--root)
      "timetable": "D:/b2/timetable.json",     시간표(--timetable). 서버에 `seed-timetable --cohort`로 넣은 그 파일
      "tokenFile": "D:/b2/runner-token.txt",   러너 토큰 한 줄(`server` cli의 `cohort-token`이 낸 값)
      "api": "https://…",                      생략하면 기본 API
      "year": 2027,                            생략 가능. 올해 필기 폴더의 해(`필기/2027`). 작년은 그 앞 해다. 없으면 명령줄 기본값
      "codexUsageDir": "D:/studyez/_llm/usage" 생략 가능. 러너들이 다른 설치본에서 돌면 같은 폴더를 가리켜야 한다
    }

runs 폴더가 다르므로 잠금(`agent.lock`·`desktop-window.lock`)·`desktop-control.json`·실행 기록은 저절로 갈린다.
명령마다 프로필을 넘기지 않는다: 러너가 띄우는 자식 명령은 전부 `--runs`를 받으므로 거기서 다시 읽는다(`apply`).

**프로필이 있는데 토큰을 못 읽으면 멈춘다.** `server/.env`의 토큰으로 물러나면 그것은 첫 학번의 토큰이라,
이 학번의 강의가 첫 학번에 올라간다.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

NAME = "runner-profile.json"
# 프로필로 도는 프로세스와 그 자식이 자기 학번을 아는 자리. 없으면 첫 학번이다.
ENV = "STUDYEZ_COHORT"
REQUIRED = ("cohort", "root", "timetable", "tokenFile")


class ProfileError(ValueError):
    """프로필이 있지만 쓸 수 없다. 조용히 첫 학번으로 물러나지 않으려고 따로 둔다."""


@dataclass(frozen=True)
class Profile:
    cohort: str
    label: str
    root: Path
    timetable: Path
    token_file: Path
    api: str = ""
    codex_usage_dir: str = ""
    year: int = 0

    def token(self) -> str:
        try:
            value = self.token_file.read_text(encoding="utf-8").strip()
        except OSError as cause:
            raise ProfileError(f"러너 토큰 파일을 못 읽었다: {self.token_file} ({cause})") from cause
        if not value:
            raise ProfileError(f"러너 토큰 파일이 비어 있다: {self.token_file}")
        return value.splitlines()[0].strip()


def read(runs: Path | str) -> Profile | None:
    """그 runs 폴더의 프로필. 파일이 없으면 None(= 첫 학번, 예전 그대로)."""
    path = Path(runs) / NAME
    if not path.is_file():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as cause:
        raise ProfileError(f"러너 프로필을 못 읽었다: {path} ({cause})") from cause
    if not isinstance(raw, dict):
        raise ProfileError(f"러너 프로필이 객체가 아니다: {path}")
    missing = [key for key in REQUIRED if not str(raw.get(key) or "").strip()]
    if missing:
        raise ProfileError(f"러너 프로필에 빠진 것: {', '.join(missing)} ({path})")
    cohort = str(raw["cohort"]).strip()
    year = raw.get("year") or 0
    if isinstance(year, bool) or not isinstance(year, int) or (year and not 2000 <= year <= 2099):
        raise ProfileError(f"러너 프로필의 year는 2027 같은 해여야 한다: {year!r} ({path})")
    return Profile(
        cohort=cohort, label=str(raw.get("label") or cohort).strip(),
        root=Path(str(raw["root"])).expanduser(), timetable=Path(str(raw["timetable"])).expanduser(),
        token_file=Path(str(raw["tokenFile"])).expanduser(),
        api=str(raw.get("api") or "").strip(), codex_usage_dir=str(raw.get("codexUsageDir") or "").strip(), year=year)


def cohort() -> str:
    """이 프로세스의 학번. 빈 문자열이면 첫 학번이다."""
    return os.environ.get(ENV, "").strip()


def enter(profile: Profile | None, environ=os.environ) -> None:
    """이 프로세스(와 여기서 띄우는 자식)가 그 학번으로 돈다고 적는다.

    프로필이 없으면 학번 표시를 지운다 — 다른 학번 러너의 환경을 물려받은 채 첫 학번 일을 하지 않게."""
    if profile is None:
        environ.pop(ENV, None)
        return
    environ[ENV] = profile.cohort
    if profile.codex_usage_dir:
        # Codex 동시 실행 잠금. 계정이 하나라 러너가 몇이든 같은 폴더에서 세어야 한다(studyez_llm/execution.py).
        environ["STUDYEZ_CODEX_USAGE_DIR"] = profile.codex_usage_dir


def apply(args, *, default_root: str, default_years: tuple[str, str] | None = None) -> Profile | None:
    """`python -m runner …`의 인자에 프로필을 입힌다. 명령줄에 직접 준 값이 먼저다.

    토큰은 환경 변수보다도 먼저다: 환경 변수는 다른 학번 러너에게서 물려받은 것일 수 있다."""
    profile = read(args.runs)
    enter(profile)
    if profile is None:
        return None
    if str(args.root) == default_root:
        args.root = str(profile.root)
    if not args.timetable:
        args.timetable = str(profile.timetable)
    if not args.token:
        args.token = profile.token()
    if not args.api and profile.api:
        args.api = profile.api
    if profile.year and default_years:
        # 올해·작년 폴더. 명령줄 기본값은 첫 학번의 해라, 그대로 두면 이 학번의 올해 필기를 못 본다.
        if getattr(args, "this", None) == default_years[0]:
            args.this = str(profile.year)
        if getattr(args, "prev", None) == default_years[1]:
            args.prev = str(profile.year - 1)
    return profile
