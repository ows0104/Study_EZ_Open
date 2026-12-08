# -*- coding: utf-8 -*-
"""의학연구 1 족보를 풀이용 족보(jokbo-solve)의 원천 꼴로 옮긴다 (2026-12-07).

    python docs/changes/2026-12-07-research-jokbo-solve/build_source.py [--cut 261208-1445] [--report]

생식·성장·발달 1 때의 변환기(docs/changes/2026-12-01-repro-jokbo-solve/build_source.py)를 그대로 쓰고
이 블럭의 값(과목·원본 두 판·절단 섹션 → 시간표 칸·id 머리 `mr`)만 바꿔 끼운다.
출력: `runs/_materials/의학연구 1/jokbo-solve/source/` (git 밖).
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load_base():
    spec = importlib.util.spec_from_file_location(
        "repro_build_source", HERE.parent / "2026-12-01-repro-jokbo-solve" / "build_source.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


SUBJECT = "의학연구 1"
BOOK_DIR = Path.home() / "SynologyDrive" / SUBJECT / "족보"
BOOKS = {
    "2026판": (BOOK_DIR / "2026" / "의학연구1 족보.pdf", "d8b58512cf7678cf88b86d938d73c75157c49f4207cd255b8cd575fefe9f9c4f"),
    "2020판": (BOOK_DIR / "2020" / "2020 의학연구1.pdf", "99c5bad429c83fdde032a7083f5dd1a8c76b3a3a00f800af4764dd835293d85f"),
}

# 절단 섹션 → 올해 시간표 칸(제목은 패널에 보일 강의 이름).
# 8 「연구계획서 작성법 및 조사도구(설문지) 작성」은 올해 두 칸, B 「통계학」은 통계강의 여섯 칸이다 —
# 모두에 붙이고 문항별 소속은 assign/mr-L8.json · assign/mr-LB.json으로 가른다.
# 9 「연구윤리」는 강의 칸에만 붙인다(사례학습 칸은 같은 교수의 이어지는 시간).
EVENTS = {
    "1": [("official-8cce2e1c481d", "서론: 연구방법론 총론")],
    "2": [("official-4e62b9103293", "인과성 평가와 연구의 타당도")],
    "3": [("official-7bdd231e1b2f", "연구설계-1: 사례군연구, 단면연구, 생태학적연구")],
    "4": [("official-83b23a66b252", "연구설계-2: 환자대조군 연구")],
    "5": [("official-0e1a2ceb99bf", "연구설계-3: 코호트연구")],
    "6": [("official-dace2f55ef7a", "연구설계-4: 실험역학연구 및 무작위배정임상시험")],
    "7": [("official-f992abc39402", "연구설계-5: 신뢰도/타당도 및 바이어스")],
    "8": [("official-ae0e7db4b5d7", "조사도구(설문지) 작성 및 입력"),
          ("official-4de502f75c7c", "연구계획서 작성법 및 학생 주도 연구 실습 소개")],
    "9": [("official-ab408f1a43e4", "연구윤리 강의")],
    "B": [("official-183e02c47ca8", "통계강의-1: T검정과 분산분석(모수/비모수 분석)"),
          ("official-02a7dd406111", "통계강의-2: 상관분석 및 선형회귀분석"),
          ("official-93677a83805d", "통계강의-3: 카이제곱 및 피셔정확성검정, McNemar"),
          ("official-66de68688713", "통계강의-4: 로짓회귀분석 및 반복측정 자료분석"),
          ("official-6afdc5fa9cf0", "통계강의-5: 생존분석"),
          ("official-f2752d3b09fd", "통계강의-6: 연구대상수 산출")],
}


DINGBATS = str.maketrans("➀➁➂➃➄➅➆➇➈", "①②③④⑤⑥⑦⑧⑨")   # 옛 판(2016)의 선지 표지
# 「연구윤리」 섹션에 흡수된 Critical Appraisal 서술형(나눠 준 논문을 읽고 쓰는 문제, 답 없음)과 그 조각.
# 논문이 없으면 풀 수 없고 연구윤리 내용도 아니라 풀이 자료에서 뺀다(report의 artifacts에 남는다).
APPRAISAL = ("논문을 읽고 다음 물음에 답하는 문제입니다", "세 문제를 합쳐서 A4", "1080/07853890")


def repaired(clean):
    """절단기가 소수 「0.69」의 0을 문항 번호로 읽어 잘라 낸 뒷부분(0번·00번)을 앞 문항에 다시 붙인다.
    코호트 섹션의 「…비율이 22.1 이다.」도 같은 꼴로 22번이 되어 있다(2020-14, 2019-7의 선지 1 뒷부분).
    잘린 뒷부분에 선지가 있으면 앞 문항의 선지로 준다(발문 끝에 붙은 선지는 변환기가 나눈다)."""
    def run(questions, norm):
        fixed, dropped = [], []
        for q in questions:
            if q["stem"].lstrip().startswith(APPRAISAL):
                dropped.append(q)
                continue
            tail = q["no"] in ("0", "00") or (q["no"] == "22" and q["stem"].lstrip().startswith(("1 이다.", "1이다.")))
            if tail and fixed and not fixed[-1].get("options"):
                prev = fixed[-1] = dict(fixed[-1])
                prev["stem"] = prev["stem"].rstrip() + " " + q["no"] + "." + q["stem"].lstrip()
                prev["pages"] = sorted(set(prev.get("pages") or []) | set(q.get("pages") or []))
                if q.get("options"):
                    prev["options"] = q["options"]
                continue
            fixed.append(q)
        out, notes, artifacts, merged = clean(fixed, norm)
        return out, notes, artifacts + dropped, merged
    return run


def apply_manual(root: Path) -> None:
    """손으로 다시 옮긴 세트(`source-manual/<setId>.json`)가 있으면 절단 판에서 만든 세트 대신 쓴다.

    통계학 섹션은 서술형·OX 묶음·SPSS 출력 표가 많아 절단기가 문항 경계를 잘못 잡았다(소문항이 문항으로,
    정답 줄이 발문으로). 원본을 보고 다시 옮긴 파일은 amgi 세트 꼴 그대로이고, 문항 그림은
    `source-manual/figures/`에 두고 세트의 `_figures`({문항 id: [파일 이름]})에 적는다.
    """
    manual = root / "source-manual"
    if not manual.is_dir():
        return
    # 같이 읽는 것: `extra.json`(빠진 문항 끼워 넣기), `no-figures.json`(그림을 뗄 문항 id 목록)
    import shutil
    import fitz
    src = root / "source"
    figdir = src / "webapp" / "public" / "pastexam-figures"
    index_path = figdir / "index.json"
    fig_index = json.loads(index_path.read_text(encoding="utf-8"))
    for path in sorted(manual.glob("mr-*.json")):
        s = json.loads(path.read_text(encoding="utf-8"))
        old = json.loads((src / "data" / "pastexam" / path.name).read_text(encoding="utf-8"))
        for it in old["items"]:
            fig_index.pop(it["pastExamItemId"], None)
        for item_id, names in (s.pop("_figures", None) or {}).items():
            entries = []
            for name in names:
                shutil.copyfile(manual / "figures" / name, figdir / name)
                pix = fitz.Pixmap(str(figdir / name))
                entries.append({"file": name, "w": pix.width, "h": pix.height})
            fig_index[item_id] = entries
        s = {**{k: old[k] for k in ("id", "ref", "title", "lectures", "sources")}, **s}
        (src / "data" / "pastexam" / path.name).write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
        print("손으로 옮긴 세트:", path.stem, len(s["items"]), "문항")
    # 절단기가 앞 문항의 선지에 붙여 버려 문항으로 서지 못한 것(`extra.json`: 세트 → [{"_after": 앞 문항 id, …문항}]).
    extra = manual / "extra.json"
    for set_id, items in (json.loads(extra.read_text(encoding="utf-8")) if extra.exists() else {}).items():
        path = src / "data" / "pastexam" / f"{set_id}.json"
        s = json.loads(path.read_text(encoding="utf-8"))
        for item in items:
            item = dict(item)
            after = item.pop("_after")
            ids = [it["pastExamItemId"] for it in s["items"]]
            if item["pastExamItemId"] in ids:
                continue
            at = ids.index(after) + 1
            s["items"].insert(at, item)
            for g in s["groups"]:
                if g["from"] < at <= g["from"] + g["count"]:
                    g["count"] += 1
                elif g["from"] >= at:
                    g["from"] += 1
        path.write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
    # 글만 있는 문항에 붙은 「문항 전체 원본」 그림(절단기의 needs_figure 과대). 원본 교정이 아니라 화면에 알리지 않는다.
    plain = manual / "no-figures.json"
    for item_id in (json.loads(plain.read_text(encoding="utf-8")) if plain.exists() else []):
        fig_index.pop(item_id, None)
    index_path.write_text(json.dumps(fig_index, ensure_ascii=False, indent=1), encoding="utf-8")


# 처음 올린 판(절단 판 261204-2154)의 문항 id를 지킨다. 2026-12-08 재절단(261208-1445, 교수표 고침)부터 절단기가
# 2020판 본문의 「6 연구대상의 타당성…」 머리를 잡아 2019 13~15번이 섹션 6이 아니라 7에 선다. id가 바뀌면 해설·교정
# (`explain/mr-L6.json`·`fixes/mr-L6.json`, 이미 `moveTo: 261207_07`)과 학생 풀이 기록이 끊긴다 — 옛 세트·옛 id로 되돌린다.
KEEP = {"mr_7_2019_13": ("mr-L6", "mr_6_2019_13"), "mr_7_2019_14": ("mr-L6", "mr_6_2019_14"),
        "mr_7_2019_15": ("mr-L6", "mr_6_2019_15")}


def _regroup(s: dict, profs: dict) -> None:
    """세트의 구획을 다시 짠다: 최신 연도부터, 같은 해는 (교수)끼리 원천 순서로(변환기와 같은 규칙)."""
    items, ordered, groups = s["items"], [], []
    for y in sorted({it["yearLabel"] for it in items}, reverse=True):
        by: dict[tuple, list] = {}
        for it in (it for it in items if it["yearLabel"] == y):
            by.setdefault(tuple(profs[it["pastExamItemId"]]), []).append(it)
        for p, its in by.items():
            groups.append({"professors": list(p), "years": [y], "from": len(ordered), "count": len(its)})
            ordered.extend(its)
    s["items"], s["groups"] = ordered, groups


def _profs(s: dict) -> dict:
    return {it["pastExamItemId"]: g["professors"] for g in s["groups"]
            for it in s["items"][g["from"]:g["from"] + g["count"]]}


def keep_ids(root: Path) -> None:
    import shutil
    pastexam = root / "source" / "data" / "pastexam"
    regions = root / "source" / "regions"
    figdir = root / "source" / "webapp" / "public" / "pastexam-figures"
    index_path = figdir / "index.json"
    fig_index = json.loads(index_path.read_text(encoding="utf-8"))
    sets = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in pastexam.glob("mr-*.json")}
    profs = {k: _profs(s) for k, s in sets.items()}
    touched = set()
    for src_set, s in sets.items():
        for it in list(s["items"]):
            new_id = it["pastExamItemId"]
            if new_id not in KEEP:
                continue
            dest_set, old_id = KEEP[new_id]
            s["items"].remove(it)
            it["pastExamItemId"] = old_id
            sets[dest_set]["items"].append(it)
            profs[dest_set][old_id] = profs[src_set].pop(new_id)
            if (regions / f"{new_id}.png").exists():
                shutil.copyfile(regions / f"{new_id}.png", regions / f"{old_id}.png")
            if new_id in fig_index:
                entries = []
                for e in fig_index.pop(new_id):
                    name = e["file"].replace(new_id, old_id, 1)
                    shutil.copyfile(figdir / e["file"], figdir / name)
                    entries.append({**e, "file": name})
                fig_index[old_id] = entries
            touched |= {src_set, dest_set}
            print(f"id 유지: {new_id} → {dest_set}/{old_id}")
    for k in touched:
        _regroup(sets[k], profs[k])
        (pastexam / f"{k}.json").write_text(json.dumps(sets[k], ensure_ascii=False, indent=1), encoding="utf-8")
    index_path.write_text(json.dumps(fig_index, ensure_ascii=False, indent=1), encoding="utf-8")


def manual_professors(root: Path, cut: Path) -> None:
    """손으로 옮긴 세트(`source-manual/`)는 구획을 그대로 들고 와 교수가 비어 있다(통계학: 처음 절단 판의 B 칸이 비었다).
    비어 있는 구획만 절단 판 그 섹션의 연도 칸으로 채운다 — 추정하지 않고, 칸이 없으면 그대로 비운다."""
    pastexam = root / "source" / "data" / "pastexam"
    cells = {}
    for f in cut.glob("L*.json"):
        d = json.loads(f.read_text(encoding="utf-8"))
        cells[d["lecture_key"]] = d["stats"].get("professors_by_year", {})
    for path in sorted((root / "source-manual").glob("mr-*.json")):
        out = pastexam / path.name
        s = json.loads(out.read_text(encoding="utf-8"))
        by_year = cells.get(s.get("ref"), {})
        filled = 0
        for g in s["groups"]:
            if not g["professors"] and len(g["years"]) == 1:
                y = g["years"][0]
                names = by_year.get(y[2:] if y.startswith(("19", "20")) else y) or []
                if names:
                    g["professors"] = list(names)
                    filled += g["count"]
        out.write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"손으로 옮긴 세트 교수 칸: {path.stem} {filled}문항")


# 2시간 강의의 둘째 칸(확정 시간표 2026.11.12에서 따로 선 칸) → 첫 칸의 세트 키. 같은 족보 문서를 둘째 칸에도 둔다.
# 연구윤리는 강의(1시간째) 뒤 사례학습 1·2가 같은 교수의 이어지는 두 시간이다(사용자 12-08 「2시간째 칸에도 붙여줘」).
ALSO = {
    "261208_05": ["official-d9967cccc507"],
    "261208_07": ["official-d78607859062"],
    "261209_01": ["official-553ad326a280", "official-e56709c0d2e2"],
    "261209_05": ["official-c3e5fad6a534"],
    "261209_07": ["official-65f703c56326"],
    "261210_01": ["official-71c296d2a35f"],
}


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--cut" not in argv:
        argv += ["--cut", "261208-1445"]
    base = load_base()
    if "--manual-only" in argv:      # 손으로 옮긴 세트만 다시 얹는다(다른 세트·그림은 건드리지 않는다)
        apply_manual(base.main_repo() / "runs" / "_materials" / SUBJECT / "jokbo-solve")
        return 0
    titles = {eid: title for pairs in EVENTS.values() for eid, title in pairs}
    base.SUBJECT = SUBJECT
    base.MATERIALS = base.main_repo() / "runs" / "_materials" / SUBJECT
    base.BOOKS = BOOKS
    base.SECTION_EVENTS = {key: [eid for eid, _ in pairs] for key, pairs in EVENTS.items()}
    base.PREFIX = "mr"
    base.event_title = lambda ev: titles[ev["id"]]
    base.clean_questions = repaired(base.clean_questions)
    split = base.split_inline_options
    base.split_inline_options = lambda stem: split(stem.translate(DINGBATS))
    code = base.main(argv)
    apply_manual(base.MATERIALS / "jokbo-solve")
    manual_professors(base.MATERIALS / "jokbo-solve", base.MATERIALS / argv[argv.index("--cut") + 1])
    keep_ids(base.MATERIALS / "jokbo-solve")
    # 「연구계획서 작성법…」 칸은 시간표 분류가 실습이지만 한 교수가 하는 강의다(분반 아님).
    path = base.MATERIALS / "jokbo-solve" / "source" / "data" / "events.json"
    events = json.loads(path.read_text(encoding="utf-8"))
    for key, ev in events.items():
        ev["group"] = False
        if ALSO.get(key):
            ev["also"] = ALSO[key]
    path.write_text(json.dumps(events, ensure_ascii=False, indent=1), encoding="utf-8")
    return code


if __name__ == "__main__":
    sys.exit(main())
