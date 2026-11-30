"""일꾼이 한글을 `?` 로 바꿔 쓴 JSON 을 되돌리는가(`quizgen/encoding_guard.py`).

2026-11-09~11-29 예습 덱 6개에서 실제로 깨진 문자열을 그대로 쓴다. 수선 일꾼이
PowerShell 5.1 에서 `@'…'@ | python -` 로 파이썬을 돌려 한글이 `?` 가 됐다.
"""

import json
import types

import pytest

from quizgen import encoding_guard as g
from quizgen import runbase
from quizgen.prequiz import run as pre_run

# 2026-11-29 251201_07 c003 — 깨지기 전과 뒤.
GOOD = "혼자 앉기 같은 기능을 developmental milestone(발달 이정표)으로 볼 때, 그 기능의 획득 시점은 연령과 어떤 관계가 있는가?"
BAD = "?? ?? ?? ??? developmental milestone(?? ???)?? ? ?, ? ??? ?? ??? ??? ?? ??? ????"


@pytest.mark.parametrize("s", [
    BAD,
    "?? 10?",
    "200 cells/?L ??",
    "Avibactam? ???? Ambler class? ????",
    "HPV? E6? {{c1::p53}}, E7? {{c1::Rb}}? ??? ????.",
])
def test_실제로_깨진_문자열을_알아본다(s):
    assert g.garbled(s)


@pytest.mark.parametrize("s", [
    GOOD,
    "평균 10개",
    "이것이 맞는가??",              # 한글이 남아 있으면 깨진 것이 아니다
    "What is the Ambler class?",    # 물음표 하나는 평범한 문장
    "Is it A? Or B?",
    "",
])
def test_멀쩡한_문자열은_건드리지_않는다(s):
    assert not g.garbled(s)


def _deck(q: str, a: str = "특정 연령에 획득할 것으로 기대되는 기능") -> bytes:
    return json.dumps({"cards": [{"id": "c003", "q": q, "a": a}]},
                      ensure_ascii=False, indent=2).encode("utf-8")


def test_깨진_수정은_일꾼_전_판으로_되돌린다(tmp_path):
    f = tmp_path / "items.raw.json"
    f.write_bytes(_deck("소아 진찰에서 어떤 기능을 developmental milestone(발달 이정표)으로 삼는가?"))
    before = g.snapshot(tmp_path)
    original = f.read_bytes()
    f.write_bytes(_deck(BAD))
    actions = g.check(tmp_path, before)
    assert f.read_bytes() == original
    assert [a["action"] for a in actions] == ["restored"]
    assert actions[0]["samples"] == [BAD]


def test_멀쩡한_수정은_그대로_둔다(tmp_path):
    f = tmp_path / "items.raw.json"
    f.write_bytes(_deck("옛 질문은 무엇인가?"))
    before = g.snapshot(tmp_path)
    f.write_bytes(_deck(GOOD))
    assert g.check(tmp_path, before) == []
    assert GOOD in f.read_text(encoding="utf-8")


def test_원래_있던_깨진_모양은_새로_생긴_것이_아니다(tmp_path):
    """이미 들어 있던 문자열(예: 영어 원문의 `??`)은 이번 일꾼 탓이 아니다."""
    f = tmp_path / "items.raw.json"
    f.write_bytes(_deck("What?? is this", a="그대로"))
    before = g.snapshot(tmp_path)
    f.write_bytes(_deck("What?? is this", a="고친 답"))
    assert g.check(tmp_path, before) == []
    assert "고친 답" in f.read_text(encoding="utf-8")


def test_새로_생긴_깨진_파일은_치워서_단계를_멈춘다(tmp_path):
    before = g.snapshot(tmp_path)
    (tmp_path / "items.raw.json").write_bytes(_deck(BAD))
    actions = g.check(tmp_path, before)
    assert [a["action"] for a in actions] == ["quarantined"]
    assert not (tmp_path / "items.raw.json").exists()
    assert (tmp_path / "items.raw.json.garbled").exists()


def test_읽을_수_없는_JSON은_다른_검사에_맡긴다(tmp_path):
    f = tmp_path / "items.raw.json"
    f.write_bytes(_deck(GOOD))
    before = g.snapshot(tmp_path)
    f.write_bytes(b"{ not json ??")
    assert g.check(tmp_path, before) == []


def _args():
    return types.SimpleNamespace(domain=None, model="", timeout=600, force=False, jobs=4,
                                 repair_rounds=2, note="", hint="",
                                 annotation_evidence=False, skip_reproduce=False, pdf=None)


def test_agent가_일꾼_뒤에_되돌리고_기록한다(tmp_path, monkeypatch):
    """**검사가 실제로 일꾼 호출에 붙어 있는가.** 함수만 멀쩡하고 안 불리면 소용없다."""
    f = tmp_path / "items.raw.json"
    f.write_bytes(_deck("옛 질문은 무엇인가?"))
    original = f.read_bytes()

    def fake(prompt, *, cwd, **kwargs):
        (cwd / "items.raw.json").write_bytes(_deck(BAD))
        return {"cost_usd": 0.0, "usage": {}, "models": {}, "text": "Verified."}

    monkeypatch.setattr(runbase, "run_agent", fake)
    pre_run.Runner(tmp_path, _args()).agent("본문", "수선1")
    assert f.read_bytes() == original
    log = [json.loads(line) for line in
           (tmp_path / "encoding_guard.jsonl").read_text(encoding="utf-8").splitlines()]
    assert log[0]["label"] == "수선1" and log[0]["action"] == "restored"


def test_agent는_일꾼이_죽어도_되돌린다(tmp_path, monkeypatch):
    f = tmp_path / "items.raw.json"
    f.write_bytes(_deck("옛 질문은 무엇인가?"))
    original = f.read_bytes()

    def fake(prompt, *, cwd, **kwargs):
        (cwd / "items.raw.json").write_bytes(_deck(BAD))
        raise RuntimeError("세션 한도")

    monkeypatch.setattr(runbase, "run_agent", fake)
    with pytest.raises(RuntimeError):
        pre_run.Runner(tmp_path, _args()).agent("본문", "수선1")
    assert f.read_bytes() == original
