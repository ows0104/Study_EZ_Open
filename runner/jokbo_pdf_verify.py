# -*- coding: utf-8 -*-
"""runner.jokbo_pdf가 자른 영역을 원본에서 다시 읽어 확인한다.

    python -m runner.jokbo_pdf_verify 261207_01 261207_02 ...   # 같은 과목의 편들

2026-11-30 verify_pdfs.py(docs/changes/2026-11-30-jokbo-pdf-sweep)를 과목을 가리지 않게 옮긴 것이다.

- 넘침: 영역 안에 자기 말고 다른 「번호.」 줄(=다른 문항 시작)이 있으면 실패. 붙인 조각(문항 안 번호 목록)의 번호는 뺀다.
- 잘림: 조각 JSON의 보기 개수만큼 ①…/1)… 표시가 영역 안에 있어야 한다(마지막 보기 표시 포함).
  붙인 문항은 떼어졌던 조각의 보기로 본다. 보기가 없다고 적힌 문항은 따로 목록으로 낸다 — 눈으로 볼 것.
- 강의 머리: 영역 안에 13pt 이상 줄(강의 머리 상자)이 있으면 실패.
- 개수: 조각 JSON 항목 수 = PDF에 넣은 문항 + 절단 오류로 뺀 줄 + 붙인 조각.
- 가짜 경계: 영역이 멈춘 「번호.」 줄은 족보 전체(모든 강의 조각)의 실제 문항 시작 줄이어야 한다. 아니면 문항 안의
  번호 목록·표 값에서 멈춘 것(잘림)이다. 보기가 없는 문항도 이것으로 잡힌다.
- 연도: 문항을 자른 줄 위의 연도 머리 = 그 문항의 연도(같은 쪽에 해마다 반복된 같은 문항이 있다).
- 해시: manifest의 sha256 = 파일 바이트.
- 쪽 머리: exam-floor/1 파서(`own_exam_pages`)가 고른 쪽 = 「같은 교수 기출 우선」 문항의 쪽.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

import fitz

from runner import jokbo_pdf as B
from studyez_contracts.roots.generation_v4 import own_exam_pages

MARKS = ["①②③④⑤⑥⑦⑧", ["1)", "2)", "3)", "4)", "5)", "6)", "7)", "8)"], ["(1)", "(2)", "(3)", "(4)", "(5)", "(6)", "(7)", "(8)"]]


HARD = ("manifest에 없다", "개수 ", "해시 불일치", "쪽 머리 판정")


def is_hard(message: str) -> bool:
    """PDF를 달면 안 되는 실패(파일·쪽 머리가 어긋남). 나머지는 사람이 볼 표시다 — 대개 절단본이 문항을 잘못 가른 자리."""
    return any(mark in message for mark in HARD)


def verify(run_ids: list[str] | None = None) -> tuple[dict[str, list[str]], list[str]]:
    """(편마다 실패·표시 목록, 보기가 없다고 적힌 문항). B.configure가 먼저다. run_ids가 없으면 manifest의 모든 편."""
    dest = B.RUNS / "_materials" / B.SUBJECT / "jokbo-pdf"
    m = json.loads((dest / "manifest.json").read_text(encoding="utf-8"))
    runs = {rid: run for rid, run in m["runs"].items() if run_ids is None or rid in run_ids}
    books = {n: fitz.open(p) for n, p in B.BOOKS.items()}
    book_objs = {n: B.Book(n, p) for n, p in B.BOOKS.items()}
    fails: dict[str, list[str]] = {rid: [] for rid in runs}
    noopt: list[str] = []
    for rid in run_ids or []:
        if rid not in runs:
            fails[rid] = [f"{rid} manifest에 없다"]

    # 족보 전체의 실제 문항 시작 줄(판, 쪽, y). 절단 판의 모든 강의 JSON을 같은 find로 찾는다.
    starts_of: dict[Path, set] = {}

    def starts(cut: Path) -> set:
        if cut not in starts_of:
            found = set()
            for f in cut.glob("L*.json"):
                for q in json.loads(f.read_text(encoding="utf-8"))["questions"]:
                    if q["no"] == "0":
                        continue
                    for bo in book_objs.values():          # 옛 판 문항은 두 판 모두에 있을 수 있다 — 둘 다 센다
                        hit = bo.find(q)
                        if hit:
                            found.add((bo.name, hit[0], round(hit[1]["bbox"][1])))
            starts_of[cut] = found
        return starts_of[cut]

    def stopped_at(book, part):
        """이 조각을 멈추게 한 머리 줄(없으면 None — 단 끝까지 갔다)."""
        bo = book_objs[book]
        pno, rect = part["page"], part["rect"]
        col = 0 if rect[0] < 100 else 1
        nxt = [a for a in bo.anchors(pno) if a["col"] == col and a["bbox"][1] > rect[1] + 4]
        return min(nxt, key=lambda a: a["bbox"][1]) if nxt else None

    for rid, run in runs.items():
        bad = fails[rid]
        slice_json = Path(run["slice"]).with_suffix(".json")
        data = json.loads(slice_json.read_text(encoding="utf-8"))
        real = starts(slice_json.parent.parent.parent if slice_json.parent.parent.name == "교수별" else slice_json.parent)
        placed = [r for r in run["questions"] if r["located"]]
        merged = run.get("mergedSplits", [])
        notes = run.get("answerNotes", [])
        typed = [r for r in run["questions"] if not r["located"]]      # 원본 영역을 못 찾아 글로 옮긴 문항
        if typed:
            bad.append(f"{rid} 원본 영역을 못 찾아 글로 옮긴 문항 {run['unlocated']}")
        if len(placed) + len(typed) + len(run["parseArtifacts"]) + len(merged) + len(notes) != len(data["questions"]):
            bad.append(f"{rid} 개수 {len(placed)}+{len(run['parseArtifacts'])}+{len(merged)} != {len(data['questions'])}")
        if hashlib.sha256((dest / run["file"]).read_bytes()).hexdigest() != run["sha256"]:
            bad.append(f"{rid} 해시 불일치")
        out = fitz.open(dest / run["file"])
        text = "".join(f"## S2 physical PDF page {i + 1}\n" + page.get_text() for i, page in enumerate(out))
        want = sorted(p for r in placed + typed if not r["reference"] for p in r.get("outPages", []))
        if own_exam_pages(text) != want or out.page_count != sum(len(r.get("outPages", [])) for r in placed + typed + notes):
            bad.append(f"{rid} 쪽 머리 판정 {own_exam_pages(text)} != {want} (쪽 {out.page_count}, 문항 {len(placed)})")
        for r in placed:
            same = [x for x in data["questions"] if x["year"] == r["year"] and x["no"] == r["no"]]
            q = same[0]
            conts = r.get("continuations") or []
            if conts:      # 보기는 떼어졌던 조각 쪽에 있다
                q = next((x for x in data["questions"] if x["year"] == r["year"] and x["no"] in conts and x.get("options")), q)
            lines, lines_pno = [], []
            for part in r["parts"]:
                page = books[r["book"]][part["page"] - 1]
                for b in page.get_text("dict", clip=fitz.Rect(part["rect"]))["blocks"]:
                    for ln in b.get("lines", []):
                        if fitz.Rect(ln["bbox"]).y0 >= part["rect"][1] - 1:
                            lines.append("".join(s["text"] for s in ln["spans"]))
                            lines_pno.append((lines[-1], part["page"]))
                            if max(s["size"] for s in ln["spans"]) >= B.LECT_HEAD_SIZE:
                                bad.append(f"{rid} {r['year']}-{r['no']} 강의 머리 포함: {lines[-1].strip()[:20]}")
            joined = "\n".join(lines)
            allowed = {re.sub(r"\D", "", r["no"]), *conts}
            others = [t.strip()[:30] for t, pno in lines_pno if B.q_start(t, pno) and B.q_start(t, pno).group(1) not in allowed]
            if others:
                bad.append(f"{rid} {r['year']}-{r['no']} 넘침: {others[:3]}")
            bo = book_objs[r["book"]]
            first = r["parts"][0]
            head = [x for x in bo.lines(first["page"]) if abs(x["bbox"][1] - (first["rect"][1] + 2)) < 1.5
                    and (x["col"] == (0 if first["rect"][0] < 100 else 1))]
            if head and not conts and bo.year_at(first["page"], head[0]).replace(" ", "") != r["year"].replace(" ", ""):
                bad.append(f"{rid} {r['year']}-{r['no']} 연도 머리가 다르다: {bo.year_at(first['page'], head[0])}")
            last = r["parts"][-1]
            stop = stopped_at(r["book"], last)
            # 「주1.」 주관식 머리는 절단기가 문항으로 안 잡지만 실제 문항 시작이다
            if (stop is not None and B.q_start(stop["text"], last["page"]) and not stop["text"].lstrip().startswith("주")
                    and (r["book"], last["page"], round(stop["bbox"][1])) not in real):
                bad.append(f"{rid} {r['year']}-{r['no']} 가짜 경계에서 멈춤(잘림): {last['page']}쪽 「{stop['text'].strip()[:25]}」")
            n = len(q.get("options") or [])
            if not n:
                noopt.append(f"{rid} {r['year']}-{r['no']}")
                continue
            if not any(all(mk[i] in joined for i in range(min(n, len(mk)))) for mk in MARKS):
                bad.append(f"{rid} {r['year']}-{r['no']} 보기 {n}개 표시가 영역에 다 없다")
    return fails, noopt


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    B.configure(B.cut_of(argv[0]))
    fails, noopt = verify(argv)
    flat = [f for rows in fails.values() for f in rows]
    print("\n".join(flat) or "통과")
    print(f"보기가 없다고 적힌 문항 {len(noopt)}개(주관식이거나 절단기가 보기를 못 읽은 것 — 눈으로 볼 것): {noopt}")
    return 1 if any(is_hard(f) for f in flat) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
