"""의학연구 1 — 2시간 통강 6칸 나누기·연구계획서 칸 분류·연구설계/통계 분야 줄. 바뀐 13칸과 새 6칸만 쓴다.

전체 재시드(`seed-timetable`)를 쓰지 않는다. 그것은 없는 칸을 지우고 강의를 다시 잇는다.
12-04·12-06 도구들과 같은 틀이다: `timetable-patch.json`의 칸만, DB 값이 검토한 「전」 또는 「후」와
정확히 같을 때만 쓴다. 새 칸은 「전」이 없음(행 없음)이다.

강의(`lecture`) 표는 한 가지만 쓴다 — 새 뒤 칸(14:00 등)의 교시에 앉은 강의인데 아직 어느 칸에도 안 붙고
관리자 확인도 없는 것(나누기 전에 올라온 뒤 시간 필기)을 그 칸에 붙인다. 그 밖의 강의 행은 그대로인지 확인한다.

    server/.venv/Scripts/python.exe docs/changes/2026-12-08-research1-hour-split/update.py --database production
    ... --database production --apply --output runs/_development/2026-12-08-research1-hour-split/production.json
    ... --sqlite <러너 사본 studyez.db> --apply --output ...
    되돌리기: 같은 명령에 --reverse (새 칸을 지우고 13칸을 되돌린다. 새 칸에 붙은 강의는 연결만 비운다)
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
# 이 판 뒤에 검토된 판. 원본이 그 판이어도 받는다.
LATER = [ROOT / "docs/changes/2026-12-08-research1-part-numbers/source.json"]
COHORT = "b26"
COLUMNS = ("date", "start_time", "end_time", "title", "details", "professor", "category",
           "course", "course_key", "slot")


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


def inputs():
    rows, patch = read(SOURCE), read(HERE / "timetable-patch.json")
    own, current = read(HERE / "source.json")["after_sha256"], hashlib.sha256(SOURCE.read_bytes()).hexdigest()
    assert current in {own} | {read(p)["after_sha256"] for p in LATER}, "시간표 원본이 검토한 판과 다르다"
    by_id = {r["id"]: r for r in rows}
    assert len(patch) == len({p["after"]["id"] for p in patch}) == 19
    assert sum(p["before"] is None for p in patch) == 6
    for pair in patch:
        assert pair["before"] is None or pair["before"]["id"] == pair["after"]["id"]
        assert current != own or pair["after"] == by_id[pair["after"]["id"]], "패치가 원본과 다르다"
    return patch


def values(raw):
    if raw is None:
        return None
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


def lecture_key(row):
    return (row["subject"], row["run_id"])


def update_database(engine, *, apply=False, reverse=False):
    from sqlalchemy import MetaData, delete, insert, select, update
    patch = inputs()
    metadata = MetaData()
    metadata.reflect(bind=engine, only=["timetable_event", "lecture"])
    events, lectures = metadata.tables["timetable_event"], metadata.tables["lecture"]
    ids = [p["after"]["id"] for p in patch]
    added = {p["after"]["id"] for p in patch if p["before"] is None}
    old = {p["after"]["id"]: values(p["before"]) for p in patch}
    new = {p["after"]["id"]: values(p["after"]) for p in patch}
    origin, target = (new, old) if reverse else (old, new)
    receipt = {"source_sha256": hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
               "patch_sha256": fingerprint(patch), "reverse": reverse, "applied": False}

    def state(conn):
        found = {r["id"]: normalized(r) for r in conn.execute(select(events).where(events.c.id.in_(ids))).mappings()}
        return {i: found.get(i) for i in ids}

    with engine.begin() as conn:
        if engine.dialect.name == "postgresql" and apply:
            conn.exec_driver_sql("SET LOCAL lock_timeout = '10s'")
            conn.exec_driver_sql("LOCK TABLE timetable_event, lecture IN SHARE ROW EXCLUSIVE MODE")
        present = state(conn)
        assert present == origin or present == target, "DB가 검토한 전·후 어느 쪽과도 다르다; 멈춘다"
        others = fingerprint(sorted((dict(r) for r in conn.execute(
            select(events).where(events.c.id.notin_(ids))).mappings()), key=lambda r: r["id"]))
        lecture_rows = {lecture_key(r): dict(r) for r in conn.execute(select(lectures)).mappings()}

        # 새 뒤 칸에 붙일 강의: 그 날·그 교시, 연결 없음, 확인 없음.
        relink = {}
        for event_id in sorted(added):
            event = new[event_id]
            for key, row in lecture_rows.items():
                slot_end = max(row["slot"], row["slot_end"] or row["slot"])
                on_slot = str(row["date"]) == str(event["date"]) and row["slot"] <= event["slot"] <= slot_end
                if reverse:
                    if row["timetable_event_id"] == event_id and not row["match_confirmed"]:
                        relink[key] = None
                elif on_slot and row["timetable_event_id"] is None and not row["match_confirmed"]:
                    relink[key] = event_id
        receipt["relinked_lectures"] = {f"{s}/{r}": v for (s, r), v in relink.items()}
        untouched = fingerprint(sorted((row for key, row in lecture_rows.items() if key not in relink),
                                       key=lecture_key))

        if apply and (present != target or relink):
            if present != target:
                for event_id in ids:
                    row = target[event_id]
                    if row is None:
                        conn.execute(delete(events).where(events.c.id == event_id))
                    elif present[event_id] is None:
                        extra = {"cohort": COHORT} if "cohort" in events.c else {}
                        conn.execute(insert(events).values(id=event_id, **extra, **row))
                    else:
                        conn.execute(update(events).where(events.c.id == event_id).values(**row))
            for (subject, run_id), event_id in relink.items():
                conn.execute(update(lectures).where(lectures.c.subject == subject, lectures.c.run_id == run_id)
                             .values(timetable_event_id=event_id))
            receipt["applied"] = True

        final = state(conn)
        assert final == (target if apply else present)
        assert fingerprint(sorted((dict(r) for r in conn.execute(
            select(events).where(events.c.id.notin_(ids))).mappings()), key=lambda r: r["id"])) == others, \
            "다른 칸이 바뀌었다"
        after_lectures = {lecture_key(r): dict(r) for r in conn.execute(select(lectures)).mappings()}
        assert after_lectures.keys() == lecture_rows.keys(), "강의 행 수가 바뀌었다"
        assert fingerprint(sorted((row for key, row in after_lectures.items() if key not in relink),
                                  key=lecture_key)) == untouched, "붙이기 대상 밖의 강의가 바뀌었다"
        if apply:
            assert all(after_lectures[k]["timetable_event_id"] == v for k, v in relink.items())
        receipt.update(events=len(final), changed_events=sum(present[k] != target[k] for k in target),
                       was=("target" if present == target else "origin"), other_events_sha256=others,
                       patched_sha256=fingerprint(final))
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
