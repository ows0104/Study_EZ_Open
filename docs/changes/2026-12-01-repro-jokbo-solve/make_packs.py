# -*- coding: utf-8 -*-
"""해설 작성자에게 줄 세트별 입력(packs/<setId>.json)을 만든다 (2026-12-01).

    python docs/changes/2026-12-01-repro-jokbo-solve/make_packs.py

`runner.jokbo_solve pack` 결과에 이 블럭에만 있는 것을 더한다:
- `region`: 원본 족보에서 문항 전체를 잘라 낸 그림(대조용) — 절단 글자·선지 경계·정답을 여기서 확인한다
- `optionsFromStem`: 절단기가 발문에 붙여 둔 선지를 build_source가 나눈 문항(경계 확인 필요)
- `notes`: 올해(2026)·작년(2025)·재작년(2023) 필기 경로
- `merges`: 빌드가 자동으로 합친 중복·변형 묶음(그림이 다른 같은 발문은 합치면 안 된다 — duplicates로 떼기)
"""
from __future__ import annotations

import json
import re
import sys
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO))

from runner import jokbo_solve as js  # noqa: E402

EDITION = "repro-1"
ROOT = js.default_root(js.edition_subject(EDITION))
SRC = ROOT / "source"
NOTES = Path.home() / "SynologyDrive" / js.edition_subject(EDITION) / "필기"


def note_files(title: str, years=("2026", "2025", "2023")) -> list[str]:
    key = re.sub(r"[\s\-~·()/、,]", "", unicodedata.normalize("NFC", title))[:6]
    out = []
    for y in years:
        d = NOTES / y
        if not d.is_dir():
            continue
        for f in sorted(d.iterdir()):
            name = re.sub(r"[\s\-~·()/、,]", "", unicodedata.normalize("NFC", f.name))
            if key and key in name and f.suffix.lower() == ".pdf":
                out.append(str(f))
    return out


def main() -> int:
    events = json.loads((SRC / "data" / "events.json").read_text(encoding="utf-8"))
    build = ROOT / EDITION
    merges_by_set: dict[str, list] = {}
    for lec in json.loads((build / "index.json").read_text(encoding="utf-8"))["lectures"]:
        doc = json.loads((build / lec["file"]).read_text(encoding="utf-8"))
        for it in doc["items"]:
            if it.get("mergedFrom"):
                merges_by_set.setdefault(it["setId"], []).append(
                    {"lecture": lec["number"], "kind": "duplicate", "primary": it["id"],
                     "copies": [m["id"] for m in it["mergedFrom"]], "keyConflict": bool(it.get("keyConflict"))})
        groups: dict[str, list] = {}
        for it in doc["items"]:
            if it.get("variantGroup"):
                groups.setdefault(it["variantGroup"], []).append(it["id"])
        for gid, ids in groups.items():
            set_id = next(it["setId"] for it in doc["items"] if it["id"] == ids[0])
            merges_by_set.setdefault(set_id, []).append({"lecture": lec["number"], "kind": "variant", "ids": ids})
    out_dir = ROOT / "packs"
    out_dir.mkdir(parents=True, exist_ok=True)
    for m in json.loads((SRC / "data" / "pastexam" / "index.json").read_text(encoding="utf-8"))["sets"]:
        s = json.loads((SRC / "data" / "pastexam" / m["file"]).read_text(encoding="utf-8"))
        p = js.pack(SRC, ROOT, s["id"])
        raw = {e["pastExamItemId"]: e for e in s["items"]}
        lectures = [{"key": k, **events[k]} for k in s["lectures"]]
        notes = []
        for lec in lectures:
            notes += [n for n in note_files(lec["title"]) if n not in notes]
        for it in p["items"]:
            e = raw[it["id"]]
            region = SRC / "regions" / f"{it['id']}.png"
            it["region"] = str(region) if region.exists() else None
            it["book"], it["bookPages"] = e.get("book"), e.get("pages")
            it["numberLabel"] = e.get("numberLabel")
            it["answerText"] = e.get("answerText")
            if e.get("optionsFromStem"):
                it["optionsFromStem"] = True
        pack = {**p, "lectures": lectures, "notes": notes, "merges": merges_by_set.get(s["id"], []),
                "books": {"2026판": str(Path.home() / "SynologyDrive/생식성장발달 1/족보/2026/생성발1 족보 2026.pdf"),
                          "2020판": str(Path.home() / "SynologyDrive/생식성장발달 1/족보/2020/2020 생식성장발달1.pdf")}}
        (out_dir / f"{s['id']}.json").write_text(json.dumps(pack, ensure_ascii=False, indent=1), encoding="utf-8")
        print(s["id"], len(p["items"]), "notes", len(notes), "merges", len(pack["merges"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
