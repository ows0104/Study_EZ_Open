# -*- coding: utf-8 -*-
"""쓸기가 풀이용 족보(jokbo-solve/1)를 스스로 만들어 올린다 (2026-12-08, docs/changes/2026-12-08-jokbo-solve-auto).

블럭이 시작될 때마다 사람이 세션에 시켜야 강의 패널의 「족보」 칸이 생겼다(생식·성장·발달 1 12-01, 의학연구 1 12-07 —
과목마다 변환 스크립트·판 등록·해설·업로드). 이제 쓸기가 과목마다 다음을 한다.

1. 편마다 정해진 족보 조각(`runs/<run_id>/bank/jokbo.json`)에서 「절단 섹션 → 시간표 칸」을 읽는다.
2. 절단 판을 원천 꼴로 옮긴다(`runner.jokbo_solve_source`). 절단 판·붙는 칸·변환 규칙이 그대로면 다시 만들지 않는다.
3. 강의별 풀이 자료를 빌드하고(`runner.jokbo_solve`, 판 이름 `auto`) 바뀐 강의만 **학생 공개로** 올린다.
4. 해설이 빠진 문항이 있으면 해설 일꾼(`runner.jokbo_solve_explain`, Codex)을 창 없는 별도 프로세스로 띄운다.
   일꾼이 쓴 해설은 다음 쓸기의 빌드에 얹혀 올라간다.

지키는 것
- **손으로 만든 판이 있는 과목은 건드리지 않는다**(`jokbo_solve.manual_subjects`), 쓸기가 만든 표시(`auto-state.json`)가 없는
  `jokbo-solve/` 폴더도 건드리지 않는다.
- 지나간 블럭은 일감이 아니다: 붙은 강의의 마지막 날이 `PAST_DAYS`일보다 전이면 아무것도 하지 않는다.
- 결함은 막지 않고 표시만 남긴다(사용자 2026-12-08 「학생 전체, 표시만 남김」): 빌드의 `problems`(선지 범위 밖 답 등)와
  원천 report의 못 찾은 문항 수를 쓸기 출력에 적는다. 계약(jokbo-solve/1)에 안 맞는 빌드는 올리지 않는다.
- PyMuPDF가 없는 실행 환경·원본 족보가 없는 PC에서는 조용히 아무것도 하지 않는다. 예외를 쓸기 밖으로 내지 않는다.
- 러너 끄기(`stopping`)가 걸려 있으면 해설 일꾼을 새로 띄우지 않는다.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from datetime import date as Date, timedelta
from pathlib import Path

FOLDER = "jokbo-solve"
STATE = "auto-state.json"
LOCK = ".auto-building"
LOCK_STALE_SECONDS = 1800
PAST_DAYS = 14
REPO = Path(__file__).resolve().parents[1]


def _read(path: Path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _sha(value) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def sections_of(runs_dir: Path, cut: Path, run_ids) -> dict[str, list[str]]:
    """절단 섹션 파일 이름 → 그 섹션이 붙을 편. 쓸기가 편마다 적어 둔 조각 판정을 그대로 읽는다."""
    out: dict[str, list[str]] = {}
    for run_id in sorted(run_ids):
        cached = _read(Path(runs_dir) / run_id / "bank" / "jokbo.json", {})
        try:
            same = cached.get("slice") and Path(cached["cut"]).resolve() == Path(cut).resolve()
        except (OSError, TypeError, KeyError, ValueError):
            same = False
        if same and (Path(cut) / (Path(cached["slice"]).stem + ".json")).is_file():
            out.setdefault(Path(cached["slice"]).stem, []).append(run_id)
    return out


def _inputs_signature(root: Path, notes_dir: Path | None, source_sig: str) -> str:
    rows = [source_sig]
    for sub in ("explain", "fixes", "assign", "dup-decisions"):
        for f in sorted((root / sub).glob("*.json")) if (root / sub).is_dir() else []:
            rows.append(f"{sub}/{f.name}:{f.stat().st_size}:{f.stat().st_mtime_ns}")
    if (root / "duplicates.json").is_file():
        rows.append(f"duplicates:{(root / 'duplicates.json').stat().st_mtime_ns}")
    if notes_dir and Path(notes_dir).is_dir():
        rows += sorted(f.name for f in Path(notes_dir).iterdir())      # 올해 교수는 필기 파일명에서 읽는다
    return _sha(rows)


def spawn_explain(runs_dir: Path, subject: str, root: Path) -> None:
    from runner import background
    log = root / "explain-auto" / "worker.log"
    background.launch([sys.executable, "-u", "-m", "runner.jokbo_solve_explain", "--runs", str(Path(runs_dir).resolve()),
                       "--subject", subject], cwd=REPO, log=log)


def sweep(runs_dir: Path, subject: str, lectures: dict[str, dict], timetable: Path, notes_dir: Path | None,
          api: str, token: str, *, today: Date | None = None, upload=None, spawn=spawn_explain) -> list[str]:
    """이 과목의 풀이용 족보를 최신으로 맞춘다. 돌려주는 값은 쓸기 출력에 적을 줄(없으면 빈 목록).

    `lectures`: run_id → {"title", "date"(YYYY-MM-DD), "notes": [필기 PDF 경로 — 올해가 앞]}. 쓸기 계획의 편들이다.
    """
    try:
        return _sweep(Path(runs_dir), subject, lectures, Path(timetable), notes_dir, api, token,
                      today or Date.today(), upload, spawn)
    except Exception as error:                         # 풀이 자료 때문에 쓸기가 멈추면 안 된다
        return [f"{subject}: 족보 풀이 자동화 실패 — {type(error).__name__}: {str(error)[:200]}"]


def _sweep(runs_dir, subject, lectures, timetable, notes_dir, api, token, today, upload, spawn) -> list[str]:
    from runner import deck, desktop_control, jokbo_solve
    if subject in jokbo_solve.manual_subjects():
        return []
    root = runs_dir / "_materials" / subject / FOLDER
    if root.is_dir() and any(root.iterdir()) and not (root / STATE).is_file():
        return []                                      # 사람이 만들던 폴더다
    cut = deck.jokbo_dir(runs_dir, subject)
    if not (cut / "cut.json").is_file():
        return []
    sections = sections_of(runs_dir, cut, lectures)
    attached = sorted({r for ids in sections.values() for r in ids})
    if not attached:
        return []
    last = max((lectures[r].get("date") or "" for r in attached), default="")
    if not last or Date.fromisoformat(last) < today - timedelta(days=PAST_DAYS):
        return []
    try:
        from runner import jokbo_solve_explain, jokbo_solve_source     # PyMuPDF가 없으면 여기서 접는다
    except ImportError:
        return []
    meta = _read(cut / "cut.json", {})
    books = [meta.get("source", {}), *meta.get("older_sources", [])]
    if not books[0].get("path") or not all(Path(b["path"]).is_file() for b in books):
        return []                                      # 원본 족보가 이 PC에 없다

    lines: list[str] = []
    state = _read(root / STATE, {})
    titles = {r: lectures[r].get("title", "") for r in attached}
    source_sig = _sha([jokbo_solve_source.VERSION, cut.name, sections, titles])
    lock = root / LOCK
    root.mkdir(parents=True, exist_ok=True)
    try:
        if lock.exists() and time.time() - lock.stat().st_mtime > LOCK_STALE_SECONDS:
            lock.unlink()
        os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
    except OSError:
        return []                                      # 다른 쓸기가 만드는 중이다
    try:
        if not (root / STATE).is_file():
            jokbo_solve.write_json(root / STATE, state)            # 「쓸기가 만든 폴더」 표시부터
        if state.get("sourceSig") != source_sig or not (root / "source" / "report.json").is_file():
            report = jokbo_solve_source.build(cut, sections, lectures, timetable, root / "source", runs=runs_dir)
            state["sourceSig"] = source_sig
            state["unlocated"] = sum(len(r.get("unlocated", [])) for r in report["sections"].values())
            state.pop("buildSig", None)
            jokbo_solve.write_json(root / STATE, state)
        jokbo_solve.write_json(root / "lectures.json", {r: lectures[r] for r in attached})

        edition = jokbo_solve.register_auto(subject)
        out = root / edition
        build_sig = _inputs_signature(root, notes_dir, source_sig)
        if state.get("buildSig") != build_sig or not (out / "index.json").is_file():
            summary = jokbo_solve.build(root / "source", root, timetable, notes_dir, edition)
            state["buildSig"] = build_sig
            state["problems"] = len(summary["problems"])
            jokbo_solve.write_json(root / STATE, state)
        index = _read(out / "index.json", {"lectures": []})

        # 바뀐 강의만 올린다. 그림은 upload가 크기로 건너뛴다.
        sent = state.get("uploaded", {})
        changed = [l["eventId"] for l in index["lectures"]
                   if sent.get(l["eventId"]) != hashlib.sha256((out / l["file"]).read_bytes()).hexdigest()]
        if changed and token:
            result = (upload or jokbo_solve.upload)(root, api, token, "all", changed, edition)
            for l in index["lectures"]:
                if l["eventId"] in changed:
                    sent[l["eventId"]] = hashlib.sha256((out / l["file"]).read_bytes()).hexdigest()
            state["uploaded"] = sent
            jokbo_solve.write_json(root / STATE, state)
            lines.append(f"{subject}: 족보 풀이 {len(result['lectures'])}강의 올림(학생 공개) · "
                         f"그림 {result['figuresSent']}개")
        elif changed:
            lines.append(f"{subject}: 족보 풀이 {len(changed)}강의를 못 올렸다 — 러너 토큰이 없다")

        count = jokbo_solve_explain.counts(root)
        todo = count["items"] - count["explained"] - count["gaveUp"]
        if todo and not desktop_control.stopping(runs_dir) and not jokbo_solve_explain.running(root):
            spawn(runs_dir, subject, root)
            lines.append(f"{subject}: 족보 해설 일꾼을 띄웠다 — {count['explained']}/{count['items']}문항 "
                         f"(로그 {root / 'explain-auto' / 'worker.log'})")
        if lines or changed:
            flags = []
            if state.get("problems"):
                flags.append(f"빌드 표시 {state['problems']}건({out / 'index.json'}의 problems)")
            if state.get("unlocated"):
                flags.append(f"원본에서 영역을 못 찾은 문항 {state['unlocated']}개")
            if count["gaveUp"]:
                flags.append(f"두 번 물어도 해설을 못 쓴 문항 {count['gaveUp']}개")
            if flags:
                lines.append(f"{subject}: 족보 풀이 표시(올렸다, 눈으로 볼 것) — {' · '.join(flags)}")
        return lines
    finally:
        try:
            lock.unlink()
        except OSError:
            pass
