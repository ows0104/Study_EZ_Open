"""칸 제목이 강의 이름뿐인 블럭은 원본에 `course`를 적는다(2026-11-29 생식·성장·발달 1).

적기 전에는 11-30이 「임상의학입문」 블럭으로, 12-02부터는 엉뚱한 직전 블럭으로 읽혀
러너가 이번 주 내내 `생식성장발달 1`을 쓸지 않았다.
"""
import json
from datetime import date
from pathlib import Path

from runner import ahead, blocks

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "data/timetable/2026_본1_2학기_시간표.json"


def test_explicit_course_makes_the_week_one_block():
    for day in ("2026-11-30", "2026-12-01", "2026-12-04"):
        found = blocks.find(date.fromisoformat(day), SOURCE)
        assert found.block is not None and found.block.name == "생식·성장·발달", day
        assert (found.block.start, found.block.end) == (date(2026, 11, 30), date(2026, 12, 4))
        assert not found.ended


def test_cells_without_course_still_take_the_title():
    rows = {r["id"]: r for r in json.loads(SOURCE.read_text(encoding="utf-8"))}
    cells = {c.title: c for c in ahead.read_cells(SOURCE)}
    assert "course" not in rows["official-fb758ea415ff"]
    assert cells["임상의학입문 1"].course == "임상의학입문"
    assert cells["집단유전학"].course == "생식·성장·발달"


def test_subject_is_found_from_the_block_key_before_any_notes(tmp_path):
    (tmp_path / "_pairs").mkdir()
    (tmp_path / "_pairs" / "생식성장발달 1.json").write_text(
        json.dumps({"_block": "생식·성장·발달 1"}, ensure_ascii=False), encoding="utf-8")
    root = tmp_path / "drive"
    (root / "생식성장발달 1" / "필기" / "2026").mkdir(parents=True)
    (root / "감염과 면역" / "필기" / "2026").mkdir(parents=True)
    picked, note = ahead.subjects_in_block(root, "2026", tmp_path,
                                           date(2026, 11, 30), SOURCE)
    assert picked == ["생식성장발달 1"], note
