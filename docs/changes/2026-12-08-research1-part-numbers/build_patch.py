"""시간표 원본(12-08 통강 나누기 판)에서 이 작업의 판과 패치를 만든다. 원본이 그 판일 때 한 번만 돈다.

    python docs/changes/2026-12-08-research1-part-numbers/build_patch.py

12-08에 1시간 칸 둘로 나눈 통강 6쌍(12칸)의 강의 이름 끝에 「1」·「2」를 붙인다(작년 필기 이름과 같은 꼴,
`T 검정과 분산분석 1`·`… 2`). 분야 줄이 있는 칸은 세부 첫 줄(「통계) …」) 끝에, 없는 칸(연구윤리 사례학습)은
제목 끝에 붙인다. 날짜·시각·담당·분류는 그대로다.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SOURCE = ROOT / "data/timetable/2026_본1_2학기_시간표.json"
BASE = ROOT / "docs/changes/2026-12-08-research1-hour-split"


def main():
    raw = SOURCE.read_bytes()
    base_sha = json.loads((BASE / "source.json").read_text(encoding="utf-8"))["after_sha256"]
    assert hashlib.sha256(raw).hexdigest() == base_sha, "원본이 12-08 통강 나누기 판이 아니다"
    newline = "\r\n" if b"\r\n" in raw else "\n"
    rows = json.loads(raw.decode("utf-8"))
    split = json.loads((BASE / "timetable-patch.json").read_text(encoding="utf-8"))
    # 나눈 쌍: 새 칸(before 없음)과 같은 날·같은 제목·세부의 앞 칸.
    seconds = [p["after"] for p in split if p["before"] is None]
    by_id = {r["id"]: r for r in rows}
    part = {}
    for second in seconds:
        start = f"{int(second['startTime'][:2]) - 1:02d}:00"
        first = [r for r in rows if r["date"] == second["date"] and r["startTime"] == start
                 and r["title"] == second["title"] and r["details"] == second["details"]]
        assert len(first) == 1, second
        part[first[0]["id"]], part[second["id"]] = "1", "2"
    assert len(part) == 12
    patch, out = [], []
    for row in rows:
        after = dict(row)
        if row["id"] in part:
            n = part[row["id"]]
            lines = row["details"].split("\n")
            if ")" in lines[0] and not lines[0].lstrip().startswith("("):
                lines[0] = f"{lines[0]} {n}"
                after["details"] = "\n".join(lines)
            else:
                after["title"] = f"{row['title']} {n}"
            patch.append({"before": row, "after": after})
        out.append(after)
    assert by_id.keys() == {r["id"] for r in out}
    text = json.dumps(out, ensure_ascii=False, indent=2).replace("\n", newline) + newline
    SOURCE.write_bytes(text.encode("utf-8"))
    (HERE / "timetable-patch.json").write_text(json.dumps(patch, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (HERE / "source.json").write_text(json.dumps({
        "note": "의학연구 1 — 나눈 통강 12칸 강의 이름 끝에 1·2",
        "before_sha256": base_sha, "after_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"바뀐 칸 {len(patch)}")


if __name__ == "__main__":
    main()
