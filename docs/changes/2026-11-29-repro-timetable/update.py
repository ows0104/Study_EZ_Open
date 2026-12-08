"""생식·성장·발달 1 확정 시간표(0930) 반영 — 바뀐 20칸만 조건부로 고친다.

전체 재시드(`seed-timetable`)를 쓰지 않는다. 그것은 없는 칸을 지우고 강의를 다시 잇는다.
여기서는 `timetable-patch.json`의 칸만, DB 값이 검토한 「전」 또는 「후」와 정확히 같을 때만 쓴다.
강의(`lecture`) 표는 쓰지 않고 전후가 같은지 확인한다.

    server/.venv/Scripts/python.exe docs/changes/2026-11-29-repro-timetable/update.py --database production
    ... --database production --apply --output runs/_development/2026-11-29-repro-timetable/production.json
    ... --sqlite <러너 사본 studyez.db> --apply --output ...
    되돌리기: 같은 명령에 --reverse
"""
from __future__ import annotations

import argparse
from datetime import date
import hashlib
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SOURCE = ROOT / "data/timetable/2026_본1_2학기_시간표.json"
# 이 도구 뒤에 시간표 원본을 바꾼 검토 기록. 이 20칸은 바꾸지 않았다.
LATER = [ROOT / "docs/changes/2026-11-29-research1-timetable/source.json",
         ROOT / "docs/changes/2026-12-04-research1-confirmed-timetable/source.json",
         ROOT / "docs/changes/2026-12-04-research1-professors/source.json",
         ROOT / "docs/changes/2026-12-06-research1-titles/source.json",
         ROOT / "docs/changes/2026-12-08-research1-hour-split/source.json",
         ROOT / "docs/changes/2026-12-08-research1-part-numbers/source.json"]
COLUMNS = ("date", "start_time", "end_time", "title", "details", "professor", "category",
           "course", "course_key", "slot")


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


def inputs():
    rows, patch = read(SOURCE), read(HERE / "timetable-patch.json")
    # 이 칸들을 건드리지 않은 뒤의 검토된 판도 받는다(아래 패치 대조가 이 20칸을 계속 확인한다).
    reviewed = {read(HERE / "source.json")["after_sha256"]} | {read(p)["after_sha256"] for p in LATER}
    assert hashlib.sha256(SOURCE.read_bytes()).hexdigest() in reviewed, "시간표 원본이 검토한 판과 다르다"
    by_id = {r["id"]: r for r in rows}
    assert len(patch) == len({p["after"]["id"] for p in patch}) == 20
    for pair in patch:
        assert pair["before"]["id"] == pair["after"]["id"]
        assert pair["after"] == by_id[pair["after"]["id"]], "패치가 원본과 다르다"
    return patch


def values(raw):
    from app.naming import course_from_title, normalize_stem, slot_from_time
    course = (raw.get("course") or "").strip() or course_from_title(raw["title"])
    return {"date": date.fromisoformat(raw["date"]), "start_time": raw["startTime"], "end_time": raw["endTime"],
            "title": raw["title"], "details": raw["details"], "professor": raw["professor"],
            "category": raw["category"], "course": course, "course_key": normalize_stem(course),
            "slot": slot_from_time(raw["startTime"])}


def normalized(row):
    out = {k: row[k] for k in COLUMNS}
    if not isinstance(out["date"], date):
        out["date"] = date.fromisoformat(str(out["date"]))
    return out


def update_database(engine, *, apply=False, reverse=False):
    from sqlalchemy import MetaData, select, update
    patch = inputs()
    metadata = MetaData()
    metadata.reflect(bind=engine, only=["timetable_event", "lecture"])
    events, lectures = metadata.tables["timetable_event"], metadata.tables["lecture"]
    old = {p["before"]["id"]: values(p["before"]) for p in patch}
    new = {p["after"]["id"]: values(p["after"]) for p in patch}
    origin, target = (new, old) if reverse else (old, new)
    receipt = {"source_sha256": hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
               "patch_sha256": fingerprint(patch), "reverse": reverse, "applied": False}
    with engine.begin() as conn:
        if engine.dialect.name == "postgresql" and apply:
            conn.exec_driver_sql("SET LOCAL lock_timeout = '10s'")
            conn.exec_driver_sql("LOCK TABLE timetable_event, lecture IN SHARE ROW EXCLUSIVE MODE")
        present = {r["id"]: normalized(r) for r in conn.execute(
            select(events).where(events.c.id.in_(list(old)))).mappings()}
        assert present.keys() == old.keys(), f"없는 칸: {sorted(set(old) - set(present))}"
        assert present == origin or present == target, "DB가 검토한 전·후 어느 쪽과도 다르다; 멈춘다"
        others = fingerprint(sorted((dict(r) for r in conn.execute(
            select(events).where(events.c.id.notin_(list(old)))).mappings()), key=lambda r: r["id"]))
        before = fingerprint(sorted((dict(r) for r in conn.execute(select(lectures)).mappings()),
                                    key=lambda r: (r["subject"], r["run_id"])))
        if present != target and apply:
            for event_id, row in target.items():
                conn.execute(update(events).where(events.c.id == event_id).values(**row))
            receipt["applied"] = True
        final = {r["id"]: normalized(r) for r in conn.execute(
            select(events).where(events.c.id.in_(list(old)))).mappings()}
        assert final == (target if apply else present)
        assert fingerprint(sorted((dict(r) for r in conn.execute(
            select(events).where(events.c.id.notin_(list(old)))).mappings()), key=lambda r: r["id"])) == others, \
            "다른 칸이 바뀌었다"
        assert fingerprint(sorted((dict(r) for r in conn.execute(select(lectures)).mappings()),
                                  key=lambda r: (r["subject"], r["run_id"]))) == before, "강의 표가 바뀌었다"
        receipt.update(events=len(final), changed_events=sum(present[k] != target[k] for k in target),
                       was=("target" if present == target else "origin"), other_events_sha256=others,
                       lectures_sha256=before, patched_sha256=fingerprint(final))
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    where = parser.add_mutually_exclusive_group(required=True)
    where.add_argument("--database", choices=["production"])
    where.add_argument("--sqlite", type=Path, help="러너가 읽는 로컬 사본(server/local_test_data/studyez.db)")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.apply and (not args.output or args.output.exists()):
        raise SystemExit("--apply 에는 새 영수증 경로(--output)가 필요하다")
    if args.sqlite:
        if not args.sqlite.is_file():
            raise SystemExit(f"없는 파일: {args.sqlite}")
        os.environ.update(ENVIRONMENT="local-test", DATABASE_URL="sqlite:///" + args.sqlite.resolve().as_posix())
    else:
        from dotenv import load_dotenv
        load_dotenv(ROOT.parent.parent / "server/.env" if (ROOT.parent.parent / "server/.env").is_file()
                    else ROOT / "server/.env", override=True)
    sys.path.insert(0, str(ROOT / "server"))
    from app.database import engine
    result = update_database(engine, apply=args.apply, reverse=args.reverse)
    result["target"] = "production" if args.database else str(args.sqlite)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
