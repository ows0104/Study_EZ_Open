# -*- coding: utf-8 -*-
"""build_pdfs.py가 자른 영역을 원본에서 다시 읽어 확인한다.

- 넘침: 영역 안에 자기 말고 다른 「번호.」 줄(=다른 문항 시작)이 있으면 실패.
- 잘림: 조각 JSON의 보기 개수만큼 ①…/1)… 표시가 영역 안에 있어야 한다(마지막 보기 표시 포함).
- 강의 머리: 영역 안에 13pt 이상 줄(강의 머리 상자)이 있으면 실패.
- 개수: 조각 JSON 문항 수 = PDF에 넣은 문항 수 + 절단 오류로 뺀 줄 수.
- 해시: manifest의 sha256 = 파일 바이트.
- 쪽 머리: exam-floor/1 파서(`own_exam_pages`)가 고른 쪽 = 「같은 교수 기출 우선」 문항의 쪽.
"""
import hashlib, json, re, sys
from pathlib import Path
import fitz
sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
import build_pdfs as B

dest = B.RUNS / "_materials" / B.SUBJECT / "jokbo-pdf"
m = json.loads((dest / "manifest.json").read_text(encoding="utf-8"))
books = {n: fitz.open(p) for n, p in B.BOOKS.items()}
NUM = re.compile(r"^\s*(?:주|R)?(\d{1,3})\s*\.(?:\s|$)")
MARKS = ["①②③④⑤⑥⑦⑧", ["1)", "2)", "3)", "4)", "5)", "6)", "7)", "8)"], ["(1)", "(2)", "(3)", "(4)", "(5)", "(6)", "(7)", "(8)"]]
fails = []
for rid, run in m["runs"].items():
    data = json.loads(Path(run["slice"]).with_suffix(".json").read_text(encoding="utf-8"))
    qs = {(q["year"], q["no"]): q for q in data["questions"]}
    placed = [r for r in run["questions"] if r["located"]]
    if len(placed) + len(run["parseArtifacts"]) != len(data["questions"]):
        fails.append(f"{rid} 개수 {len(placed)}+{len(run['parseArtifacts'])} != {len(data['questions'])}")
    if hashlib.sha256((dest / run["file"]).read_bytes()).hexdigest() != run["sha256"]:
        fails.append(f"{rid} 해시 불일치")
    from studyez_contracts.roots.generation_v4 import own_exam_pages
    out = fitz.open(dest / run["file"])
    text = "".join(f"## S2 physical PDF page {i + 1}\n" + page.get_text() for i, page in enumerate(out))
    want = [i + 1 for i, r in enumerate(placed) if not r["reference"]]
    if own_exam_pages(text) != want or out.page_count != len(placed):
        fails.append(f"{rid} 쪽 머리 판정 {own_exam_pages(text)} != {want} (쪽 {out.page_count}, 문항 {len(placed)})")
    for r in placed:
        q = qs[(r["year"], r["no"])]
        lines = []
        for part in r["parts"]:
            page = books[r["book"]][part["page"] - 1]
            for b in page.get_text("dict", clip=fitz.Rect(part["rect"]))["blocks"]:
                for ln in b.get("lines", []):
                    if fitz.Rect(ln["bbox"]).y0 >= part["rect"][1] - 1:
                        lines.append("".join(s["text"] for s in ln["spans"]))
                        if max(s["size"] for s in ln["spans"]) >= B.LECT_HEAD_SIZE:
                            fails.append(f"{rid} {r['year']}-{r['no']} 강의 머리 포함: {lines[-1].strip()[:20]}")
        text = "\n".join(lines)
        own = re.sub(r"\D", "", r["no"])
        others = [l.strip()[:30] for l in lines if NUM.match(l) and NUM.match(l).group(1) != own]
        if others:
            fails.append(f"{rid} {r['year']}-{r['no']} 넘침: {others[:3]}")
        n = len(q.get("options") or [])
        if n:
            ok = any(all((mk[i] if isinstance(mk, list) else mk[i]) in text for i in range(min(n, len(mk)))) for mk in MARKS)
            if not ok:
                fails.append(f"{rid} {r['year']}-{r['no']} 보기 {n}개 표시가 영역에 다 없다")
print("\n".join(fails) or "통과")
print(f"검사 {sum(len(r['questions']) for r in m['runs'].values())}문항")
