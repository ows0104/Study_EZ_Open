# -*- coding: utf-8 -*-
"""족보 절단 판을 풀이용 족보(jokbo-solve)의 원천 꼴로 옮긴다 — 과목을 가리지 않는다.

생식·성장·발달 1(docs/changes/2026-12-01-repro-jokbo-solve/build_source.py)과 의학연구 1
(docs/changes/2026-12-07-research-jokbo-solve/build_source.py)에서 과목마다 손으로 적던 것 —
원본 두 판의 경로, 절단 섹션 → 시간표 칸 — 을 절단 판의 `cut.json`과 쓸기의 족보 조각 판정에서 읽는다
(docs/changes/2026-12-08-jokbo-solve-auto). 손으로 만든 판(감염과 면역·repro-1·research-1)은 이 모듈을 쓰지 않는다.

입력
- 절단 판 `runs/_materials/<과목>/<판>/L*.json` (강의 섹션 전체 — 교수별 조각이 아니다)
- `sections`: 섹션 파일 이름(확장자 없이, 「L8_연구계획서-…」) → 그 섹션이 붙을 시간표 칸 run_id들.
  쓸기가 편마다 정한 족보 조각(`runs/<run_id>/bank/jokbo.json`)의 파일 이름이 곧 섹션이다.
- `lectures`: run_id → {"title": 패널에 보일 강의 이름}

출력(git 밖 — 족보 원문은 제3자 저작물): `<dest>/`
- data/pastexam/index.json · <setId>.json   amgi pastexam 꼴(runner.jokbo_solve가 읽는 꼴)
- data/lecture-map.json · data/events.json   세트 키(시간표 칸 run_id) → 칸 id·제목·분반 여부
- webapp/public/pastexam-figures/            문항 그림 + index.json
- regions/<itemId>.png                       문항 전체 원본(해설 작성·대조용, 사이트에 안 올림)
- report.json                                뺀 줄·붙인 조각·못 찾은 문항·답 꼴

문항 원문·선지 순서·답안지 답은 바꾸지 않는다. 절단기가 잘못 만든 줄(답 구획의 해설 줄, 표의 행)은 빼고 report에 남긴다.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import fitz

from runner import jokbo_pdf

VERSION = "jokbo-solve-source/1"     # 변환 규칙이 바뀌면 올린다 — 쓸기가 원천을 다시 만든다
CIRCLED = "①②③④⑤⑥⑦⑧⑨"
DINGBATS = str.maketrans("➀➁➂➃➄➅➆➇➈", CIRCLED)          # 옛 판의 선지 표지
OPT_HEAD = re.compile(r"^\s*(?:[①②③④⑤⑥⑦⑧⑨]|\(?[1-9][)．.]\s)\s*")
ZOOM = 2.0
GROUP_TITLES = ("TBL", "CBL", "PBL")


def prefix_of(subject: str) -> str:
    """문항·세트 id 머리. 과목마다 달라야 다른 블럭과 id가 겹치지 않는다(학생 기록이 문항 id에 달린다)."""
    return "j" + hashlib.sha1(subject.encode("utf-8")).hexdigest()[:6]


def section_key(stem: str, data: dict) -> str:
    key = "TBL" if stem.startswith("LTBL") else str(data.get("lecture_key") or stem[1:].split("_")[0])
    return re.sub(r"[^A-Za-z0-9]", "", key) or hashlib.sha1(stem.encode("utf-8")).hexdigest()[:4]


def event_run_id(ev: dict) -> str:
    y, m, d = ev["date"].split("-")
    return f"{y[2:]}{m}{d}_{int(ev['startTime'][:2]) - 8:02d}"


def events_by_run_id(timetable: Path, subject: str) -> dict[str, dict]:
    """run_id → 시간표 칸. 한 자리에 칸이 둘이면 제목이 과목 이름으로 시작하는 쪽, 그래도 못 고르면 뺀다."""
    want = re.sub(r"\s+", "", subject)
    slots: dict[str, list[dict]] = {}
    for ev in json.loads(Path(timetable).read_text(encoding="utf-8")):
        if ev.get("date") and ev.get("startTime"):
            slots.setdefault(event_run_id(ev), []).append(ev)
    out = {}
    for run_id, evs in slots.items():
        if len(evs) > 1:
            evs = [e for e in evs if re.sub(r"\s+", "", e.get("title", "")).startswith(want)]
        if len(evs) == 1:
            out[run_id] = evs[0]
    return out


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


def clean_questions(questions: list[dict]) -> tuple[list[dict], list[dict], list[dict], list[dict]]:
    """족보 PDF 만들기와 같은 정리: 답 구획 해설 줄·표의 행·답 조각을 빼고, 떼어진 이어지는 부분을 붙인다.

    절단기가 소수(「0.69」)의 0을 문항 번호로 읽어 잘라 낸 뒷부분(0번·00번, 숫자로 시작)은 앞 문항에 다시 붙인다
    (의학연구 1). 숫자로 시작하지 않는 0번은 표의 행이다(생식·성장·발달 1).
    """
    kept, notes, artifacts, merged = [], [], [], []
    for q in questions:
        stem = q["stem"].lstrip()
        if stem[:1] in CIRCLED:
            notes.append(q)
            continue
        prev = kept[-1] if kept else None
        if q["no"] in ("0", "00"):
            if prev and not prev.get("options") and stem[:1].isdigit():
                prev["stem"] = prev["stem"].rstrip() + " " + q["no"] + "." + stem
                prev["pages"] = sorted(set(prev.get("pages") or []) | set(q.get("pages") or []))
                if q.get("options"):
                    prev["options"] = q["options"]
                merged.append({"year": q["year"], "no": q["no"], "into": prev["no"], "stem": q["stem"][:60]})
            else:
                artifacts.append(q)
            continue
        if (prev and not prev.get("options") and q["year"] == prev["year"] and q["no"] == "1" and prev["no"].isdigit()
                and int(prev["no"]) > 1 and q["pages"][:1] and q["pages"][0] in prev["pages"]):
            prev.setdefault("_cont", []).append(q)
            merged.append({"year": q["year"], "no": q["no"], "into": prev["no"], "stem": q["stem"][:60]})
            continue
        kept.append(dict(q))
    out = []
    for q in kept:
        if (len(jokbo_pdf.norm(re.sub(r"-\s*\d+\s*-", "", q["stem"]))) < 6 and not q.get("options")
                and not q.get("_cont")):
            artifacts.append(q)
            continue
        out.append(q)
    return out, notes, artifacts, merged


_INLINE = [
    lambda k: re.escape(CIRCLED[k - 1]),
    lambda k: rf"(?<![\d/.]){k}\)",
    lambda k: rf"(?:(?<=\s)|^){k}\.(?!\d)",
]


def split_inline_options(stem: str) -> tuple[str, list[str]]:
    """절단기가 선지를 발문에 붙여 둔 문항(「… 옳은 것은? 1) 감염 시 … 2) …」). 1부터 차례로 3개 이상 이어진
    표지만 선지로 본다. 못 가르면 그대로 둔다(선지 없는 서술형으로 남는다)."""
    stem = stem.translate(DINGBATS)
    for pat in _INLINE:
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


def _options(raw: list[str] | None) -> list[str]:
    return [OPT_HEAD.sub("", o.translate(DINGBATS), count=1).strip() for o in raw or []]


def build(cut: Path, sections: dict[str, list[str]], lectures: dict[str, dict], timetable: Path, dest: Path,
          runs: Path | None = None) -> dict:
    """절단 판 → 원천. `sections`에 없는 섹션은 건너뛴다(report에 남는다). 돌려주는 값은 report."""
    cut, dest = Path(cut), Path(dest)
    jokbo_pdf.configure(cut, runs=runs)
    subject = jokbo_pdf.SUBJECT
    prefix = prefix_of(subject)
    books = {name: jokbo_pdf.Book(name, path) for name, path in jokbo_pdf.BOOKS.items()}
    main, older = list(books)[0], list(books)[1:]
    slots = events_by_run_id(timetable, subject)

    events = {}
    for run_ids in sections.values():
        for run_id in run_ids:
            ev = slots.get(run_id)
            if ev is None:
                continue
            events[run_id] = {
                "eventId": ev["id"], "title": (lectures.get(run_id) or {}).get("title") or ev.get("title", ""),
                "group": ev.get("category") == "practice" or ev.get("title", "").strip().upper() in GROUP_TITLES}

    pastexam = dest / "data" / "pastexam"
    figdir = dest / "webapp" / "public" / "pastexam-figures"
    regions = dest / "regions"
    for d in (pastexam, figdir, regions):
        d.mkdir(parents=True, exist_ok=True)
    fig_index: dict[str, list[dict]] = {}
    index: list[dict] = []
    report: dict = {"version": VERSION, "cut": cut.name, "subject": subject, "prefix": prefix, "sections": {},
                    "books": {k: str(b.path) for k, b in books.items()}}

    for f in sorted(cut.glob("L*.json")):
        data = json.loads(f.read_text(encoding="utf-8"))
        targets = [r for r in sections.get(f.stem, []) if r in events]
        if not targets:
            report["sections"][f.stem] = {"skipped": "올해 시간표 칸에 안 붙었다", "questions": len(data["questions"])}
            continue
        key = section_key(f.stem, data)
        set_id = f"{prefix}-L{key}"
        by_year = (data.get("stats") or {}).get("professors_by_year", {})
        questions, notes, artifacts, merged = clean_questions(data["questions"])
        items, unlocated, seen = [], [], set()
        for q in questions:
            year_label = re.sub(r"\s+", "", q["year"])
            year_label = re.sub(r"[^A-Za-z0-9-]", "", year_label) or "0000"
            no = re.sub(r"[^A-Za-z0-9-]", "", q["no"]) or "x"
            item_id = f"{prefix}_{key}_{year_label}_{no}"
            while item_id in seen:
                item_id += "b"
            seen.add(item_id)
            options = _options(q.get("options"))
            stem = q["stem"].strip()
            for c in q.get("_cont", []):
                stem += "\n" + c["stem"].strip()
                if not options and c.get("options"):
                    options = _options(c["options"])
            split_from_stem = False
            if not options:
                stem, options = split_inline_options(stem)
                split_from_stem = bool(options)
            # 이 문항이 어느 판에서 왔나: `src`가 있으면 옛 판, 없으면 올해 판. 그 판에서 못 찾으면 다른 판도 본다.
            own = older if q.get("src") is not None and older else [main]
            hit = None
            for bname in own + [b for b in books if b not in own]:
                found = books[bname].find(q)
                if found:
                    hit = (books[bname], *found)
                    break
            figs, region_parts = [], []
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
                pbook = books[own[0]]
                whole = [(p, pbook.doc[p - 1].rect) for p in q.get("pages") or [] if 1 <= p <= pbook.doc.page_count]
                if whole:
                    render(pbook.doc, whole, regions / f"{item_id}.png")
            if q.get("figures"):
                fbook = hit[0] if hit else books[own[0]]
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
            year = re.match(r"\d{4}", year_label)
            items.append({
                "pastExamItemId": item_id,
                "year": int(year.group()) if year else 0,
                "yearLabel": year_label,
                "number": int(re.sub(r"\D", "", q["no"].split("-")[-1]) or 0),
                "numberLabel": q["no"],
                "stem": stem,
                "choices": options,
                **parse_answer({**q, "stem": stem}, len(options)),
                "verification": "pending",
                **({"optionsFromStem": True} if split_from_stem else {}),
                "book": hit[0].name if hit else None,
                "pages": sorted({p for p, _ in region_parts}) if region_parts else q.get("pages"),
                "_professors": prof,
            })
        # 구획: 같은 (연도, 교수)끼리 이어지게. 최신 연도부터, 같은 해는 원천 순서.
        ordered, groups = [], []
        for y in sorted({it["yearLabel"] for it in items}, reverse=True):
            by_prof: dict[tuple, list] = {}
            for it in items:
                if it["yearLabel"] == y:
                    by_prof.setdefault(tuple(it["_professors"]), []).append(it)
            for profs, its in by_prof.items():
                groups.append({"professors": list(profs), "years": [y], "from": len(ordered), "count": len(its)})
                ordered.extend(its)
        for it in ordered:
            it.pop("_professors")
        s = {"id": set_id, "ref": key, "title": data.get("title", f.stem), "lectures": targets,
             "sources": [x["name"] for x in data.get("sources", [])], "groups": groups, "items": ordered}
        (pastexam / f"{set_id}.json").write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
        index.append({"file": f"{set_id}.json", "id": set_id})
        report["sections"][f.stem] = {
            "setId": set_id, "lectures": targets, "questions": len(data["questions"]), "items": len(ordered),
            "answerNotes": [f"{q['year']}-{q['no']}" for q in notes],
            "artifacts": [{"year": q["year"], "no": q["no"], "stem": q["stem"][:60]} for q in artifacts],
            "mergedSplits": merged, "unlocated": unlocated,
            "missingAnswers": sum(1 for it in ordered if not it["answers"]),
            "noChoices": sum(1 for it in ordered if not it["choices"]),
            "optionsFromStem": sum(1 for it in ordered if it.get("optionsFromStem")),
            "figures": sum(len(fig_index.get(it["pastExamItemId"], [])) for it in ordered),
        }

    # 이번에 안 만든 세트 파일(섹션이 다른 칸으로 옮겨 붙었거나 빠졌다)은 지운다 — 옛 세트가 빌드에 끼지 않게.
    keep = {m["file"] for m in index} | {"index.json"}
    for old in pastexam.glob("*.json"):
        if old.name not in keep:
            old.unlink()
    (pastexam / "index.json").write_text(json.dumps({"sets": index}, ensure_ascii=False, indent=1), encoding="utf-8")
    (dest / "data" / "lecture-map.json").write_text(json.dumps({"lectures": []}), encoding="utf-8")
    (dest / "data" / "events.json").write_text(json.dumps(events, ensure_ascii=False, indent=1), encoding="utf-8")
    (figdir / "index.json").write_text(json.dumps(fig_index, ensure_ascii=False, indent=1), encoding="utf-8")
    (dest / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    return report
