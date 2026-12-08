"""시간표 원본(12-06 판)에서 이 작업의 판과 패치를 만든다. 한 번만 돈다(원본이 12-06 판일 때).

    python docs/changes/2026-12-08-research1-hour-split/build_patch.py

1. 2시간 통강 6칸을 1시간 칸 둘로 나눈다. 앞 칸은 id·시작을 그대로 두고 끝만 HH:50으로,
   뒤 칸은 새 id(`official-` + sha256("research1-hour-split|<원래 id>|2")의 앞 12자)로 다음 정각부터 원래 끝까지.
2. 12-08 10:00 「연구계획서 작성법 및 학생 주도 연구 실습 소개」 분류 practice → lecture.
3. 연구설계-1~5·통계강의-1~6: 제목을 과목 「의학연구 1」로, 세부 첫 줄을 「연구설계) …」·「통계) …」로
   (감염과 면역 1차의 「감염학) …」과 같은 모양). 괄호 줄(담당교수·시각)은 그대로 둔다.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SOURCE = ROOT / "data/timetable/2026_본1_2학기_시간표.json"
BASE_SHA = "4425acd3d974494dbaf851c4da6d9328b06df5c1a15588c29a0dddd26a5892d6"  # 12-06 판

SPLIT = ["official-183e02c47ca8", "official-02a7dd406111", "official-553ad326a280",
         "official-93677a83805d", "official-66de68688713", "official-6afdc5fa9cf0"]
PRACTICE_TO_LECTURE = ["official-4de502f75c7c"]
# id → (분야, 강의 이름). 이름은 시간표 제목+세부 맨 줄을 이은 것에서 「연구설계-n:」·「통계강의-n:」만 뗐다.
SUBJECT = {
    "official-7bdd231e1b2f": ("연구설계", "사례군연구, 단면연구, 생태학적연구"),
    "official-83b23a66b252": ("연구설계", "환자대조군 연구"),
    "official-0e1a2ceb99bf": ("연구설계", "코호트연구"),
    "official-dace2f55ef7a": ("연구설계", "실험역학연구 및 무작위배정임상시험"),
    "official-f992abc39402": ("연구설계", "신뢰도/타당도 및 바이어스"),
    "official-183e02c47ca8": ("통계", "T검정과 분산분석(모수/비모수 분석)"),
    "official-02a7dd406111": ("통계", "상관분석 및 선형회귀분석"),
    "official-93677a83805d": ("통계", "카이제곱 및 피셔정확성검정, McNemar"),
    "official-66de68688713": ("통계", "로짓회귀분석 및 반복측정 자료분석"),
    "official-6afdc5fa9cf0": ("통계", "생존분석"),
    "official-f2752d3b09fd": ("통계", "연구대상수 산출"),
}
COURSE = "의학연구 1"


def second_id(event_id: str) -> str:
    return "official-" + hashlib.sha256(f"research1-hour-split|{event_id}|2".encode()).hexdigest()[:12]


def bracketed(details: str) -> list[str]:
    return [line for line in details.split("\n") if line.strip().startswith("(") and line.strip().endswith(")")]


def main():
    raw = SOURCE.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == BASE_SHA, "원본이 12-06 판이 아니다"
    newline = "\r\n" if b"\r\n" in raw else "\n"
    rows = json.loads(raw.decode("utf-8"))
    ids = {r["id"] for r in rows}
    patch, out = [], []
    for row in rows:
        before = dict(row)
        after = dict(row)
        if row["id"] in SUBJECT:
            field, name = SUBJECT[row["id"]]
            assert row["course"] == COURSE
            after["title"] = COURSE
            after["details"] = "\n".join([f"{field}) {name}", *bracketed(row["details"])])
        if row["id"] in PRACTICE_TO_LECTURE:
            assert row["category"] == "practice"
            after["category"] = "lecture"
        extra = None
        if row["id"] in SPLIT:
            start, end = int(row["startTime"][:2]), row["endTime"]
            assert end == f"{start + 1:02d}:50", row
            after["endTime"] = f"{start:02d}:50"
            extra = dict(after, id=second_id(row["id"]), startTime=f"{start + 1:02d}:00", endTime=end)
            assert extra["id"] not in ids
        out.append(after)
        if after != before:
            patch.append({"before": before, "after": after})
        if extra:
            out.append(extra)
            patch.append({"before": None, "after": extra})
    text = json.dumps(out, ensure_ascii=False, indent=2).replace("\n", newline) + newline
    SOURCE.write_bytes(text.encode("utf-8"))
    (HERE / "timetable-patch.json").write_text(json.dumps(patch, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (HERE / "source.json").write_text(json.dumps({
        "note": "의학연구 1 — 2시간 통강 6칸 나누기, 연구계획서 칸 실습→강의, 연구설계·통계를 분야 줄로",
        "before_sha256": BASE_SHA, "after_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"바뀐 칸 {sum(p['before'] is not None for p in patch)}, 새 칸 {sum(p['before'] is None for p in patch)}")


if __name__ == "__main__":
    main()
