"""쓸기가 족보 첨부 PDF를 스스로 만든다 (docs/changes/2026-12-07-block-start-auto)."""
import json
from pathlib import Path

import pytest

fitz = pytest.importorskip("fitz")

from runner import jokbo_pdf_auto
from runner.bank_flow import sources as bank_sources

SUBJECT = "가상과목"
QUESTIONS = [("2025", "1", "가상의 첫째 문항은 무엇을 묻는가?"), ("2025", "2", "가상의 둘째 문항은 무엇을 묻는가?"),
             ("2024", "1", "지난해의 첫째 문항은 무엇이었는가?")]


def _book(path: Path) -> None:
    """한 단짜리 원본 족보: 연도 머리 아래 「번호. 지문」과 보기 다섯."""
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    font = fitz.Font("korea").buffer
    page.insert_font(fontname="kr", fontbuffer=font)
    y, year = 80, None
    for q_year, no, stem in QUESTIONS:
        if q_year != year:
            page.insert_text((40, y), q_year, fontname="kr", fontsize=11)
            year, y = q_year, y + 24
        page.insert_text((40, y), f"{no}. {stem}", fontname="kr", fontsize=9)
        y += 16
        for mark in "①②③④⑤":
            page.insert_text((40, y), f"{mark} 보기", fontname="kr", fontsize=9)
            y += 14
        y += 12
    doc.save(path)


def _cut(tmp: Path, book: Path) -> Path:
    cut = tmp / "_materials" / SUBJECT / "261207-0000"
    (cut / "교수별" / "홍길동").mkdir(parents=True)
    questions = [{"year": y, "no": n, "stem": s, "options": [f"{m} 보기" for m in "①②③④⑤"], "answer": "1", "objection": None,
                  "pages": [1], "figures": [], "needs_figure": False, "grouped": False, **({"reference": True} if y == "2024" else {})}
                 for y, n, s in QUESTIONS]
    data = {"lecture_key": "1", "title": "가상 강의", "may_contain": [], "sources": [],
            "stats": {"professors_by_year": {"25": ["홍길동"], "24": ["김철수"]},
                      "professor_filter": {"professors": ["홍길동"], "how": "필기 파일명", "reference": []}},
            "questions": questions}
    (cut / "cut.json").write_text(json.dumps({"source": {"path": str(book)}, "older_sources": []}), encoding="utf-8")
    (cut / "L1_가상-강의.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    slice_md = cut / "교수별" / "홍길동" / "L1_가상-강의.md"
    slice_md.write_text("# 족보", encoding="utf-8")
    slice_md.with_suffix(".json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return slice_md


def test_PDF가_없으면_쓸기가_만들어_단다(tmp_path):
    book = tmp_path / "2026" / "족보.pdf"
    book.parent.mkdir()
    _book(book)
    slice_md = _cut(tmp_path, book)
    pdf = bank_sources.jokbo_attachment(tmp_path, SUBJECT, "261207_01", slice_md)
    assert pdf.suffix == ".pdf" and pdf.parent.name == "jokbo-pdf"
    out = fitz.open(pdf)
    assert out.page_count == 3                                    # 한 문항 한 쪽
    assert "2025 | 홍길동 | 1번" in out[0].get_text() and "같은 교수 기출 우선" in out[0].get_text()
    assert "참고 기출" in out[2].get_text()
    row = json.loads((pdf.parent / "manifest.json").read_text(encoding="utf-8"))["runs"]["261207_01"]
    assert row["flags"] == [] and not row["unlocated"]
    # 둘째 회차는 다시 만들지 않는다
    stamp = pdf.stat().st_mtime_ns
    assert bank_sources.jokbo_attachment(tmp_path, SUBJECT, "261207_01", slice_md) == pdf and pdf.stat().st_mtime_ns == stamp
    assert jokbo_pdf_auto.notes(tmp_path, SUBJECT, "261207_01") == []
    assert not (pdf.parent / jokbo_pdf_auto.LOCK).exists()


def test_원본_족보가_없는_PC에서는_조각_그대로다(tmp_path):
    slice_md = _cut(tmp_path, tmp_path / "없는" / "족보.pdf")
    assert bank_sources.jokbo_attachment(tmp_path, SUBJECT, "261207_01", slice_md) == slice_md
    assert jokbo_pdf_auto.notes(tmp_path, SUBJECT, "261207_01") == []       # 실패로 적지 않는다


def test_원본에서_못_찾은_문항은_글로_옮겨_싣고_표시한다(tmp_path):
    book = tmp_path / "2026" / "족보.pdf"
    book.parent.mkdir()
    _book(book)
    slice_md = _cut(tmp_path, book)
    data = json.loads(slice_md.with_suffix(".json").read_text(encoding="utf-8"))
    data["questions"][1]["stem"] = "원본에 없는 지문으로 바뀐 문항"
    slice_md.with_suffix(".json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    pdf = bank_sources.jokbo_attachment(tmp_path, SUBJECT, "261207_01", slice_md)
    assert pdf.suffix == ".pdf"
    out = fitz.open(pdf)
    assert out.page_count == 3 and "원본에 없는 지문으로 바뀐 문항" in out[1].get_text()
    assert "2025 | 홍길동 | 2번" in out[1].get_text()
    notes = jokbo_pdf_auto.notes(tmp_path, SUBJECT, "261207_01")
    assert len(notes) == 1 and "글로 옮긴" in notes[0]


def test_만들다_넘어지면_조각으로_두고_같은_조각은_다시_만들지_않는다(tmp_path, monkeypatch):
    book = tmp_path / "2026" / "족보.pdf"
    book.parent.mkdir()
    _book(book)
    slice_md = _cut(tmp_path, book)
    from runner import jokbo_pdf
    calls = []
    monkeypatch.setattr(jokbo_pdf, "build_runs", lambda *a, **k: calls.append(1) or (_ for _ in ()).throw(ValueError("모양이 다르다")))
    assert bank_sources.jokbo_attachment(tmp_path, SUBJECT, "261207_01", slice_md) == slice_md
    assert bank_sources.jokbo_attachment(tmp_path, SUBJECT, "261207_01", slice_md) == slice_md
    assert len(calls) == 1
    assert "못 만들었다" in jokbo_pdf_auto.notes(tmp_path, SUBJECT, "261207_01")[0]


def test_쓸기는_안_잘린_족보를_한_번_자르고_실패한_원본은_다시_안_자른다(tmp_path, monkeypatch):
    import argparse
    from runner import cycle
    from runner.cli import materials
    root, runs = tmp_path / "root", tmp_path / "runs"
    folder = root / SUBJECT / "족보" / "2026"
    folder.mkdir(parents=True)
    (folder / "족보.pdf").write_bytes(b"%PDF-1.7")
    args = argparse.Namespace(subject=None, this="2026")
    calls, result = [], [1]
    monkeypatch.setattr(materials, "run_jokbo", lambda a: calls.append(a.subject) or result[0])
    cycle.cut_jokbo_if_uncut(args, SUBJECT, root, runs)
    cycle.cut_jokbo_if_uncut(args, SUBJECT, root, runs)          # 같은 원본 — 다시 안 자른다
    assert calls == [SUBJECT] and args.subject is None
    (folder / "족보.pdf").write_bytes(b"%PDF-1.7 new edition")     # 원본이 바뀌면 다시 시도
    result[0] = 0
    cycle.cut_jokbo_if_uncut(args, SUBJECT, root, runs)
    assert calls == [SUBJECT, SUBJECT] and not (runs / "_materials" / SUBJECT / cycle.AUTOCUT_FAILED).exists()
    # 이미 잘린 과목은 건드리지 않는다
    from runner import deck
    cut = deck.jokbo_dir(runs, SUBJECT)
    cut.mkdir(parents=True, exist_ok=True)
    (cut / "index.json").write_text("{}", encoding="utf-8")
    cycle.cut_jokbo_if_uncut(args, SUBJECT, root, runs)
    assert len(calls) == 2


def test_같은_조각으로_다시_만들면_바이트까지_같다(tmp_path):
    """요청 뒤 다시 만든 PDF가 바이트만 달라도 서버는 「원본 자료가 바뀌었다」로 게시를 거절한다(2026-12-08 의학연구 1 세 편)."""
    import time
    book = tmp_path / "2026" / "족보.pdf"
    book.parent.mkdir()
    _book(book)
    slice_md = _cut(tmp_path, book)
    first = bank_sources.jokbo_attachment(tmp_path, SUBJECT, "261207_01", slice_md)
    body = first.read_bytes()
    first.unlink()
    (first.parent / "manifest.json").unlink()
    time.sleep(1.1)                                               # 시각이 파일에 들면 여기서 달라진다
    again = bank_sources.jokbo_attachment(tmp_path, SUBJECT, "261207_01", slice_md)
    assert again.read_bytes() == body


def test_쪽_머리는_문항별_교수를_섹션_연도_칸보다_먼저_본다(tmp_path):
    """옛 판에서 흡수된 문항(의학연구 1 연구윤리 조각의 2019 Critical appraisal, 민경복)이 섹션 칸(김옥주)으로 찍히던 것."""
    import re
    book = tmp_path / "2026" / "족보.pdf"
    book.parent.mkdir()
    _book(book)
    slice_md = _cut(tmp_path, book)
    data = json.loads(slice_md.with_suffix(".json").read_text(encoding="utf-8"))
    data["questions"][1]["by"] = []                 # 옛 판 칸이 비었다 — 모른다
    data["questions"][2]["by"] = ["이영희"]          # 섹션 24 칸은 김철수
    slice_md.with_suffix(".json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    pdf = bank_sources.jokbo_attachment(tmp_path, SUBJECT, "261207_01", slice_md)
    heads = [m.group(0) for page in fitz.open(pdf) for m in re.finditer(r"\d{4} \| [^|\n]+ \| \d+번", page.get_text())]
    assert sorted(heads) == ["2024 | 이영희 | 1번", "2025 | 교수 미상 | 2번", "2025 | 홍길동 | 1번"]
