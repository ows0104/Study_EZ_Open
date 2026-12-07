# -*- coding: utf-8 -*-
"""생식·성장·발달 1 족보를 풀이용 족보(jokbo-solve)의 원천 꼴로 옮긴다 (2026-12-01).

    python docs/changes/2026-12-01-repro-jokbo-solve/build_source.py [--cut 261130-1611] [--report]

입력
- 절단 판 `runs/_materials/생식성장발달 1/<cut>/L*.json` (quizgen/jokbo.py, 강의 섹션 전체 — 교수별 조각이 아니다)
- 원본 족보 두 판 `~/SynologyDrive/생식성장발달 1/족보/{2026,2020}/…pdf` (해시를 절단 때와 대조)

출력(git 밖, 족보 원문은 제3자 저작물): `runs/_materials/생식성장발달 1/jokbo-solve/source/`
- data/pastexam/index.json · <setId>.json   amgi pastexam 꼴(runner.jokbo_solve가 읽는 꼴)
- data/lecture-map.json                       빈 목록(이 블럭은 amgi 필기 지도가 없다)
- data/events.json                            세트 키(올해 시간표 칸의 run_id) → 시간표 칸 id·제목
- webapp/public/pastexam-figures/             문항 그림 + index.json
- regions/<itemId>.png                        문항 전체 원본 잘라낸 그림(해설 작성·대조용, 사이트에 안 올림)
- report.json                                 뺀 줄·붙인 조각·못 찾은 문항·답 꼴

문항 원문·선지 순서·답안지 답은 바꾸지 않는다. 절단기가 잘못 만든 줄(답 구획의 해설 줄, 표의 행)은 빼고
report에 남긴다 — 2026-11-30 족보 PDF 만들기(build_pdfs.py)와 같은 판단이다.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path

import fitz

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]


def main_repo() -> Path:
    dotgit = REPO / ".git"
    if dotgit.is_file():
        m = re.match(r"gitdir:\s*(.+)", dotgit.read_text(encoding="utf-8").strip())
        if m:
            common = Path(m.group(1)).resolve().parents[1]
            if common.name == ".git":
                return common.parent
    return REPO


SUBJECT = "생식성장발달 1"
MATERIALS = main_repo() / "runs" / "_materials" / SUBJECT
BOOK_DIR = Path.home() / "SynologyDrive" / SUBJECT / "족보"
BOOKS = {
    "2026판": (BOOK_DIR / "2026" / "생성발1 족보 2026.pdf", "2acc2a2bf475c889405189ad6b2f32e100004ef5077060d10c40189326f2da0a"),
    "2020판": (BOOK_DIR / "2020" / "2020 생식성장발달1.pdf", "b14832a1edf5c4459aae40409a05a0b66ff9e60d03ca8aa29ee2373c2f475c83"),
}
TIMETABLE = REPO / "data" / "timetable" / "2026_본1_2학기_시간표.json"

# 절단 섹션 → 올해 시간표 칸. 「유전질환의 유전양식」은 족보에 한 섹션이고 올해는 (I)·(II) 두 칸이다 —
# 둘 다에 붙이고 문항별 소속은 assign/rp-L11.json(내용: 멘델성 → I, 비멘델성 → II)으로 가른다.
# L1 「생식 성장 발달 소개」(2016-2~2018)는 올해 시간표에 없다. LPRAC는 비어 있다.
SECTION_EVENTS = {
    "2": ["official-56beadf91637"],
    "3": ["official-0e556c263790"],
    "4": ["official-e842f9908153"],
    "5": ["official-1e2cb95bd84c"],
    "6": ["official-e6610f865b65"],
    "7": ["official-c8c4f917b54f"],
    "8": ["official-c82dbce50a65"],
    "9": ["official-c175bd1548f2"],
    "10": ["official-21f1862e4a45"],
    "11": ["official-35ef94114699", "official-a41a642bf48b"],
    "12": ["official-74d39b1b1453"],
    "13": ["official-d1a7c725fe3c"],
    "14": ["official-d2495842c534"],
    "15": ["official-8a3e67ae0f50"],
    "16": ["official-deb16ca9279d"],
    "17": ["official-334a2a8e9e9d"],
    "18": ["official-de37d0520157"],
    "TBL": ["official-c6966b87aef5"],
}
PREFIX = "rp"   # 문항·세트 id 머리. 다른 블럭이 이 스크립트를 빌려 쓸 때 바꾼다(id가 겹치지 않게)
CIRCLED = "①②③④⑤⑥⑦⑧⑨"
OPT_HEAD = re.compile(r"^\s*(?:[①②③④⑤⑥⑦⑧⑨]|\(?[1-9][)．.]\s)\s*")
ZOOM = 2.0


def load_pdf_tools():
    spec = importlib.util.spec_from_file_location("build_pdfs", REPO / "docs/changes/2026-11-30-jokbo-pdf-sweep/build_pdfs.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def event_run_id(ev: dict) -> str:
    y, m, d = ev["date"].split("-")
    return f"{y[2:]}{m}{d}_{int(ev['startTime'][:2]) - 8:02d}"


def event_title(ev: dict) -> str:
    lines = [ln.strip() for ln in (ev.get("details") or "").splitlines() if ln.strip()]
    prof = (ev.get("professor") or "").strip()
    lines = [ln for ln in lines if ln != prof and ln not in prof.split()]
    sub = " ".join(ln.lstrip("- ").strip("()") for ln in lines)
    return f"{ev['title']} {sub}".strip() if sub else ev["title"]


def render(book_doc: fitz.Document, parts: list[tuple[int, fitz.Rect]], path: Path) -> dict:
    """여러 조각(쪽, 영역)을 위아래로 이어 PNG 하나로."""
    width = max(r.width for _, r in parts)
    height = sum(r.height for _, r in parts) + 6 * (len(parts) - 1)
    out = fitz.open()
    page = out.new_page(width=width, height=height)
    y = 0.0
    for pno, rect in parts:
        page.show_pdf_page(fitz.Rect(0, y, rect.width, y + rect.height), book_doc, pno - 1, clip=rect)
        y += rect.height + 6
    pix = page.get_pixmap(matrix=fitz.Matrix(ZOOM, ZOOM), alpha=False)
    path.parent.mkdir(parents=True, exist_ok=True)
    pix.save(path)
    return {"file": path.name, "w": pix.width, "h": pix.height}


def clean_questions(questions: list[dict], norm) -> tuple[list[dict], list[dict], list[dict], list[dict]]:
    """build_pdfs.build와 같은 정리: 답 구획 해설 줄·표의 행·답 조각을 빼고, 떼어진 이어지는 부분을 붙인다."""
    kept, notes, artifacts, merged = [], [], [], []
    for q in questions:
        if q["stem"].lstrip()[:1] in CIRCLED:
            notes.append(q)
            continue
        if q["no"] == "0":
            artifacts.append(q)
            continue
        prev = kept[-1] if kept else None
        if (prev and not prev.get("options") and q["year"] == prev["year"] and q["no"] == "1" and prev["no"].isdigit()
                and int(prev["no"]) > 1 and q["pages"][:1] and q["pages"][0] in prev["pages"]):
            prev.setdefault("_cont", []).append(q)
            merged.append({"year": q["year"], "no": q["no"], "into": prev["no"], "stem": q["stem"][:60]})
            continue
        kept.append(dict(q))
    out = []
    for q in kept:
        if len(norm(re.sub(r"-\s*\d+\s*-", "", q["stem"]))) < 6 and not q.get("options") and not q.get("_cont"):
            artifacts.append(q)
            continue
        out.append(q)
    return out, notes, artifacts, merged


_INLINE = [
    ("circled", lambda k: re.escape(CIRCLED[k - 1])),
    ("paren", lambda k: rf"(?<![\d/.]){k}\)"),
    ("dot", lambda k: rf"(?:(?<=\s)|^){k}\.(?!\d)"),
]


def split_inline_options(stem: str) -> tuple[str, list[str]]:
    """절단기가 선지를 발문에 붙여 둔 문항(「… 옳은 것은? 1) 감염 시 … 2) …」). 1부터 차례로 3개 이상 이어진
    표지만 선지로 본다. 못 가르면 그대로 둔다(선지 없는 서술형으로 남는다)."""
    for _, pat in _INLINE:
        pos, cur = [], 0
        for k in range(1, 10):
            m = re.compile(pat(k)).search(stem, cur)
            if not m:
                break
            pos.append((m.start(), m.end()))
            cur = m.end()
        if len(pos) < 3:
            continue
        head = stem[:pos[0][0]].strip()
        if not head:
            continue
        opts = [stem[pos[i][1]:(pos[i + 1][0] if i + 1 < len(pos) else len(stem))].strip() for i in range(len(pos))]
        if all(opts) and max(len(o) for o in opts) < 400:
            return head, opts
    return stem, []


def parse_answer(q: dict, n_choices: int) -> dict:
    raw = (q.get("answer") or "").strip()
    out: dict = {"answers": [], "answerMode": "one_of"}
    notes = []
    if raw and re.fullmatch(r"[\d,\s]+", raw) and n_choices:
        nums = [int(x) for x in re.findall(r"\d+", raw)]
        if all(1 <= a <= n_choices for a in nums):
            out["answers"] = sorted(set(nums))
            if len(out["answers"]) > 1 and re.search(r"모두\s*고르|[2-5]\s*개|두\s*개|세\s*개", q["stem"]):
                out["answerMode"] = "all_of"
        else:
            notes.append(f"답안지 답 «{raw}»이 선지 범위 밖이라 채점하지 않는다.")
    elif raw:
        notes.append(f"답안지 답: {raw}")
    if q.get("objection"):
        notes.append(f"이의: {q['objection']}")
    if notes:
        out["answerNote"] = " ".join(notes)
    if raw:
        out["answerText"] = raw
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cut", default="261130-1611")
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args(argv)
    tools = load_pdf_tools()
    cut = MATERIALS / a.cut
    tools.load_expected(cut)

    books = {}
    for name, (path, sha) in BOOKS.items():
        got = hashlib.sha256(path.read_bytes()).hexdigest()
        if got != sha:
            raise SystemExit(f"{name} 해시가 절단 때와 다르다: {got}")
        books[name] = tools.Book(name, path)

    timetable = {e["id"]: e for e in json.loads(TIMETABLE.read_text(encoding="utf-8"))}
    events = {}
    for key, ids in SECTION_EVENTS.items():
        for eid in ids:
            ev = timetable[eid]
            events[event_run_id(ev)] = {"eventId": eid, "title": event_title(ev), "group": ev.get("category") == "practice"
                                        or ev["title"].strip().upper() in ("TBL", "CBL", "PBL")}

    dest = MATERIALS / "jokbo-solve" / "source"
    pastexam = dest / "data" / "pastexam"
    figdir = dest / "webapp" / "public" / "pastexam-figures"
    regions = dest / "regions"
    for d in (pastexam, figdir, regions):
        d.mkdir(parents=True, exist_ok=True)
    fig_index: dict[str, list[dict]] = {}
    index, report = [], {"cut": a.cut, "sections": {}, "books": {k: str(v[0]) for k, v in BOOKS.items()}}

    for f in sorted(cut.glob("L*.json")):
        data = json.loads(f.read_text(encoding="utf-8"))
        key = data["lecture_key"] if not f.name.startswith("LTBL") else "TBL"
        if key not in SECTION_EVENTS:
            report["sections"][f.stem] = {"skipped": "올해 시간표에 없음", "questions": len(data["questions"])}
            continue
        set_id = f"{PREFIX}-L{key}"
        src_books = [s["name"] for s in data.get("sources", [])]
        by_year = data["stats"].get("professors_by_year", {})
        questions, notes, artifacts, merged = clean_questions(data["questions"], tools.norm)
        items, unlocated, seen = [], [], set()
        for q in questions:
            year_label = re.sub(r"\s+", "", q["year"])
            no = re.sub(r"[^A-Za-z0-9-]", "", q["no"]) or "x"
            item_id = f"{PREFIX}_{key}_{year_label}_{no}"
            while item_id in seen:
                item_id += "b"
            seen.add(item_id)
            options = [OPT_HEAD.sub("", o, count=1).strip() for o in q.get("options") or []]
            stem = q["stem"].strip()
            for c in q.get("_cont", []):
                stem += "\n" + c["stem"].strip()
                if not options and c.get("options"):
                    options = [OPT_HEAD.sub("", o, count=1).strip() for o in c["options"]]
            split_from_stem = False
            if not options:
                stem, options = split_inline_options(stem)
                split_from_stem = bool(options)
            # 이 문항이 어느 판에서 왔나: src 0 = sources[0](2020판), 없으면 2026판
            book_order = ["2020판", "2026판"] if q.get("src") is not None else ["2026판", "2020판"]
            hit = None
            for bname in book_order:
                found = books[bname].find(q)
                if found:
                    hit = (books[bname], *found)
                    break
            figs = []
            region_parts = []
            if hit:
                book, pno, start, group = hit
                region_parts = (book.region(pno, group) if group else []) + book.region(pno, start)
                for c in q.get("_cont", []):
                    cf = book.find(c)
                    if cf:
                        region_parts += book.region(cf[0], cf[1])
                render(book.doc, region_parts, regions / f"{item_id}.png")
            else:
                # 묶음 안 번호(R2-1 등)는 머리 줄로 못 찾는다 — 대조용으로 그 쪽 전체를 둔다(사이트에는 안 쓴다).
                unlocated.append(f"{q['year']}-{q['no']}")
                pbook = books["2020판" if q.get("src") is not None else "2026판"]
                whole = [(p, pbook.doc[p - 1].rect) for p in q.get("pages") or [] if 1 <= p <= pbook.doc.page_count]
                if whole:
                    render(pbook.doc, whole, regions / f"{item_id}.png")
            if q.get("figures"):
                fbook = books["2020판" if q.get("src") is not None else "2026판"]
                for i, fg in enumerate(q["figures"]):
                    rect = fitz.Rect(fg["bbox"]) + (-4, -4, 4, 4)
                    figs.append(render(fbook.doc, [(fg["page"], rect)], figdir / f"{item_id}_f{i + 1}.png"))
            elif q.get("needs_figure") and region_parts:
                # 그림 영역을 절단기가 잡지 못했다. 문항 영역 안의 그림(비트맵)이 있으면 그것만, 없으면(벡터 표·도식)
                # 문항 전체 원본을 그림으로 단다(원문 보존).
                pics = []
                for pno, rect in region_parts:
                    page = hit[0].doc[pno - 1]
                    boxes = [fitz.Rect(b["bbox"]) for b in page.get_text("dict")["blocks"]
                             if b.get("type") == 1 and fitz.Rect(b["bbox"]).intersects(rect)]
                    boxes = [b & rect for b in boxes if (b & rect).height > 20 and (b & rect).width > 20]
                    if boxes:
                        u = boxes[0]
                        for b in boxes[1:]:
                            u |= b
                        pics.append((pno, u + (-3, -3, 3, 3)))
                if pics:
                    for i, part in enumerate(pics):
                        figs.append(render(hit[0].doc, [part], figdir / f"{item_id}_p{i + 1}.png"))
                else:
                    figs.append(render(hit[0].doc, region_parts, figdir / f"{item_id}_q.png"))
            if figs:
                fig_index[item_id] = figs
            prof = q.get("by")
            if prof is None:
                yk = year_label[2:] if year_label.startswith(("19", "20")) else year_label
                prof = by_year.get(yk) or []
            prof = [prof] if isinstance(prof, str) else list(prof)
            ans = parse_answer({**q, "stem": stem}, len(options))
            items.append({
                "pastExamItemId": item_id,
                "year": int(year_label[:4]),
                "yearLabel": year_label,
                "number": int(re.sub(r"\D", "", q["no"].split("-")[-1]) or 0),
                "numberLabel": q["no"],
                "stem": stem,
                "choices": options,
                **ans,
                "verification": "pending",
                **({"optionsFromStem": True} if split_from_stem else {}),
                "book": hit[0].name if hit else None,
                "pages": sorted({p for p, _ in region_parts}) if region_parts else q.get("pages"),
                "_professors": prof,
            })
        # 구획: 같은 (연도, 교수)끼리 이어지게. 최신 연도부터, 같은 해는 원천 순서.
        years = sorted({it["yearLabel"] for it in items}, reverse=True)
        ordered, groups = [], []
        for y in years:
            block = [it for it in items if it["yearLabel"] == y]
            by_prof: dict[tuple, list] = {}
            for it in block:
                by_prof.setdefault(tuple(it["_professors"]), []).append(it)
            for profs, its in by_prof.items():
                groups.append({"professors": list(profs), "years": [y], "from": len(ordered), "count": len(its)})
                ordered.extend(its)
        for it in ordered:
            it.pop("_professors")
        lectures = [rid for rid, ev in events.items() if ev["eventId"] in SECTION_EVENTS[key]]
        s = {"id": set_id, "ref": key, "title": data["title"], "lectures": lectures, "sources": src_books,
             "groups": groups, "items": ordered}
        (pastexam / f"{set_id}.json").write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
        index.append({"file": f"{set_id}.json", "id": set_id})
        report["sections"][f.stem] = {
            "setId": set_id, "lectures": lectures, "questions": len(data["questions"]), "items": len(ordered),
            "answerNotes": [f"{q['year']}-{q['no']}" for q in notes],
            "artifacts": [{"year": q["year"], "no": q["no"], "stem": q["stem"][:60]} for q in artifacts],
            "mergedSplits": merged, "unlocated": unlocated,
            "missingAnswers": sum(1 for it in ordered if not it["answers"]),
            "noChoices": sum(1 for it in ordered if not it["choices"]),
            "optionsFromStem": sum(1 for it in ordered if it.get("optionsFromStem")),
            "figures": sum(len(fig_index.get(it["pastExamItemId"], [])) for it in ordered),
        }

    (pastexam / "index.json").write_text(json.dumps({"sets": index}, ensure_ascii=False, indent=1), encoding="utf-8")
    (dest / "data" / "lecture-map.json").write_text(json.dumps({"lectures": []}), encoding="utf-8")
    (dest / "data" / "events.json").write_text(json.dumps(events, ensure_ascii=False, indent=1), encoding="utf-8")
    (figdir / "index.json").write_text(json.dumps(fig_index, ensure_ascii=False, indent=1), encoding="utf-8")
    (dest / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    if a.report:
        for name, r in report["sections"].items():
            print(name, {k: (len(v) if isinstance(v, list) else v) for k, v in r.items()})
    bad = [n for n, r in report["sections"].items() if r.get("unlocated")]
    if bad:
        print("못 찾은 문항:", {n: report["sections"][n]["unlocated"] for n in bad})
    return 0


if __name__ == "__main__":
    sys.exit(main())
