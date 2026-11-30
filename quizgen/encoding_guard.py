"""Codex 일꾼이 한글을 `?` 로 바꿔 쓴 JSON 을 되돌린다.

2026-11-09 부터 11-29 까지 예습 덱 6개에서 카드 8장(문자열 36개)이 「?? ?? ???」 로 깨진 채
게시됐다. 모두 같은 길이었다. 수선 단계의 일꾼이 Windows PowerShell 5.1 에서
`@'…'@ | python -` 로 파이썬을 돌렸고, PowerShell 은 외부 프로그램에 넘기는 글을
기본으로 ASCII 로 바꾸므로 한글·μ 같은 글자가 모두 `?` 가 됐다. 파이썬은 받은
그대로 `items.raw.json` 에 썼고, 일꾼은 「Verified」 를 찍고 끝냈다.

모델에게 셸을 조심하라고 적어도 지킨다는 보장이 없다. 그래서 일꾼이 돌기 전과 뒤의
JSON 을 코드가 비교한다. 뒤에만 있는 문자열 가운데 깨진 모양이 있으면,

- 원래 있던 파일이면 일꾼이 돌기 전 바이트로 되돌린다(그 호출의 다른 수정도 같이
  버려진다 — 수선 고리가 다음 회차에 다시 고친다).
- 새로 생긴 파일이면 되돌릴 판이 없다. `<이름>.garbled` 로 옮겨 그 단계가 산출물
  없음으로 멈추게 한다. 깨진 카드로 덱을 굽지 않는다.

깨진 모양은 「`??` 나 `? ?` 가 있고 한글 음절이 하나도 없는 문자열」이다. 한 문자열은
한 번에 쓰이므로 깨질 때는 한글이 전부 사라진다. 원래 한글이 없는 영어 문장에
`??` 가 우연히 새로 생기면 오탐이 되지만, 그 대가는 한 번의 수정을 버리는 것뿐이다.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

RE_MARK = re.compile(r"\?\?|\? \?")
RE_HANGUL = re.compile("[가-힣]")


def garbled(s: str) -> bool:
    return bool(RE_MARK.search(s)) and not RE_HANGUL.search(s)


def strings(o) -> list[str]:
    out: list[str] = []
    stack = [o]
    while stack:
        x = stack.pop()
        if isinstance(x, str):
            out.append(x)
        elif isinstance(x, dict):
            stack.extend(x.values())
        elif isinstance(x, list):
            stack.extend(x)
    return out


def snapshot(folder: Path) -> dict[Path, bytes]:
    """일꾼이 쓸 수 있는 자리(출력 폴더 바로 아래)의 JSON 을 바이트로 잡아 둔다."""
    return {p: p.read_bytes() for p in folder.glob("*.json") if p.is_file()}


def _parse(data: bytes):
    try:
        return json.loads(data.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None


def new_garbled(before: bytes | None, after: bytes) -> list[str]:
    """뒤에만 있는 깨진 문자열. 읽을 수 없는 JSON 은 다른 검사(validate)에 맡긴다."""
    new = _parse(after)
    if new is None:
        return []
    old = set(strings(_parse(before))) if before is not None else set()
    return [s for s in strings(new) if s not in old and garbled(s)]


def check(folder: Path, before: dict[Path, bytes]) -> list[dict]:
    """깨진 파일을 되돌리거나 치우고, 한 일을 돌려준다(빈 목록이면 아무 일도 없었다)."""
    actions: list[dict] = []
    for p in sorted(folder.glob("*.json")):
        if not p.is_file():
            continue
        after = p.read_bytes()
        old = before.get(p)
        if old == after:
            continue
        bad = new_garbled(old, after)
        if not bad:
            continue
        if old is not None:
            p.write_bytes(old)
            actions.append({"file": p.name, "action": "restored", "samples": bad[:3],
                            "count": len(bad)})
        else:
            moved = p.with_name(p.name + ".garbled")
            moved.unlink(missing_ok=True)
            p.rename(moved)
            actions.append({"file": p.name, "action": "quarantined", "samples": bad[:3],
                            "count": len(bad)})
    return actions
