# -*- coding: utf-8 -*-
"""쓸기가 만든 풀이용 족보(auto 판)에 Codex 일꾼이 해설을 쓴다 (docs/changes/2026-12-08-jokbo-solve-auto).

    python -m runner.jokbo_solve_explain --runs <runs> --subject <과목> [--max-calls N]

쓸기(`runner.jokbo_solve_auto`)가 해설이 빠진 문항이 있을 때 이 모듈을 창 없는 별도 프로세스로 띄운다 —
해설 수백 문항은 몇 시간이 걸려 10분마다 도는 쓸기 안에서 기다릴 수 없다. 쓴 해설은 다음 쓸기가 빌드에 얹어 올린다.

- 세트 하나에서 해설 없는 문항을 `BATCH`개씩 묶어 가림(읽기 전용, 도구 없음) 세션 한 번에 묻는다. 응답은 스키마로 받는다.
  입력: 문항 글·답안지 답, 원본 족보에서 잘라 낸 문항 그림(`regions/`), 그 세트 강의의 필기 글(올해 → 지난 해).
- 답안지 답·문항 원문은 바꾸지 않는다. 의문은 `answerCheck: doubt` + `caution`으로만 드러낸다(explain-guide.md와 같다).
  원천 교정(`fixes/`)은 쓰지 않는다 — 원본과 대조해 고치는 일은 사람이나 세션이 한다.
- 이미 있는 해설은 덮어쓰지 않는다(사람·세션이 쓴 것이 이긴다).
- 문항마다 두 번까지만 묻는다(`explain-auto/state.json`). 계약에 안 맞는 답·실패는 한 번으로 센다.
  사용량 한도·네트워크로 못 물은 것은 세지 않고 그 자리에서 내려간다(다음 쓸기가 다시 띄운다).
- 러너 끄기(`stopping`)·전체 일시정지가 걸리면 묻던 묶음까지만 하고 내려간다.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

from runner import desktop_control, jokbo_solve
from studyez_contracts.jokbo import JokboSolveError, validate_explain

FOLDER = "explain-auto"
LOCK = "worker.lock"
LOCK_STALE_SECONDS = 2700        # 한 번 묻는 시한(1500초)보다 길게
BATCH = 6
ATTEMPTS = 2
TIMEOUT = 1500
NOTES_CHARS = 60_000             # 한 번에 싣는 필기 글자 수
MAX_IMAGES = 14
NOT_COUNTED = ("usage limit", "try again at", "rate limit", "429", "세션 한도", "동시 실행")

SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["items"],
    "properties": {"items": {"type": "array", "items": {
        "type": "object", "additionalProperties": False,
        "required": ["id", "text", "choiceNotes", "caution", "basisKind", "basisPages", "answerCheck",
                     "proposedAnswers", "lecture"],
        "properties": {
            "id": {"type": "string"},
            "text": {"type": "string"},
            "choiceNotes": {"type": "array", "items": {"type": "string"}},
            "caution": {"type": ["string", "null"]},
            "basisKind": {"type": "string", "enum": ["notes", "knowledge"]},
            "basisPages": {"type": "array", "items": {"type": "integer"}},
            "answerCheck": {"type": "string", "enum": ["agree", "doubt", "no-key"]},
            "proposedAnswers": {"type": "array", "items": {"type": "integer"}},
            "lecture": {"type": ["string", "null"]},
        }}}},
}

TASK = """의과대학 기출(족보) 문항에 해설을 쓴다. 학생이 문제를 푼 뒤 읽고 외우는 용도다.

규칙
- 문항 원문·선지 순서·답안지 답은 바꾸지 않는다. 답안지 답이 근거상 틀려 보여도 고치지 않고
  `answerCheck`를 "doubt"로 두고 `caution`에 무엇이 왜 다른지(근거 쪽)를 적는다.
- `text`: 왜 그 답인지 핵심 기전·구분 기준·숫자를 2~5문장. 한국어, 용어는 원어 병기. 인사·칭찬·군말 없음.
- `choiceNotes`: 선지 수와 같은 길이·같은 순서. 채점 기준 답(`answers`)인 선지는 「정답.」으로 시작한다.
  오답은 무엇이 틀렸는지와 그 선지가 실제로 맞는 대상을 한 줄로. `doubt` 문항에서 근거상 맞아 보이는 다른 선지는
  「근거상 정답일 수 있음.」으로 시작한다. 선지가 없는 문항(`choices`가 빈 목록)은 빈 목록으로 둔다.
- 선지가 없는 서술형·계산 문항은 `text`의 첫 문장을 「답안지 답: …」으로 시작한다(`answerText`를 그대로 옮긴다).
  답안지에 답이 없으면 「답안지에 답이 없다.」로 시작하고 풀이를 쓴 뒤 `caution`에 추정임을 적는다.
- `answerStatus`가 "missing"인 문항은 `answerCheck`를 "no-key"로 둔다. 확신할 때만 `proposedAnswers`에 선지 번호를 적고
  `caution`에 「답안지에 답이 없어 추정」과 근거를 쓴다. 그 밖의 문항은 `proposedAnswers`를 빈 목록으로 둔다.
- `basisKind`: 아래 필기 글에 근거가 있으면 "notes"와 `basisPages`(필기의 `==p N` 쪽 번호), 없으면 "knowledge"와 빈 목록.
- `caution`: 답안지 답 의심, 필기에 없는 선지, 그림 판독 한계, 문항 글이 그림과 다르게 깨진 곳. 없으면 null.
- 문항마다 첨부 그림이 있으면 그것이 원본 족보에서 그 문항을 잘라 낸 것이다(순서는 아래 「그림」 목록). 글자가 깨졌거나
  선지 경계가 글과 다르면 그림을 믿고 해설을 쓰되, 다른 점을 `caution`에 적는다. `choiceNotes` 길이는 주어진 `choices` 수 그대로다.
- `lecture`: 「강의」가 둘 이상이면 그 문항 내용이 속한 강의의 key 하나, 가를 수 없으면 null. 강의가 하나면 null.
- 받은 문항 id 전부에 하나씩, 받은 순서대로 답한다. 다른 id를 만들지 않는다.
"""


def _read(path: Path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def source_sets(src: Path) -> list[dict]:
    base = src / "data" / "pastexam"
    return [_read(base / Path(m["file"]).name, None) for m in _read(base / "index.json", {"sets": []})["sets"]]


def pending(root: Path) -> list[tuple[dict, list[dict]]]:
    """(세트, 해설이 없고 아직 물을 수 있는 문항) — 세트 순서 그대로."""
    attempts = _read(root / FOLDER / "state.json", {}).get("attempts", {})
    out = []
    for s in source_sets(root / "source"):
        if not s:
            continue
        have = _read(root / "explain" / f"{s['id']}.json", {})
        todo = [e for e in s["items"] if e["pastExamItemId"] not in have
                and attempts.get(e["pastExamItemId"], 0) < ATTEMPTS]
        if todo:
            out.append((s, todo))
    return out


def counts(root: Path) -> dict:
    """쓸기가 한 줄로 적을 것: 문항 수, 해설 수, 두 번 물어도 못 쓴 문항 수."""
    attempts = _read(root / FOLDER / "state.json", {}).get("attempts", {})
    items = explained = gave_up = 0
    for s in source_sets(root / "source"):
        if not s:
            continue
        have = _read(root / "explain" / f"{s['id']}.json", {})
        for e in s["items"]:
            items += 1
            if e["pastExamItemId"] in have:
                explained += 1
            elif attempts.get(e["pastExamItemId"], 0) >= ATTEMPTS:
                gave_up += 1
    return {"items": items, "explained": explained, "gaveUp": gave_up}


def notes_text(root: Path, lectures: dict, run_ids: list[str]) -> str:
    """그 세트 강의들의 필기 글. 올해 필기가 앞, 쪽마다 `==p N`. 추출은 한 번만 하고 `explain-auto/notes/`에 둔다."""
    parts, left = [], NOTES_CHARS
    for run_id in run_ids:
        for pdf in (lectures.get(run_id) or {}).get("notes", []):
            pdf = Path(pdf)
            if not pdf.is_file() or left <= 0:
                continue
            cache = root / FOLDER / "notes" / (re.sub(r"[^A-Za-z0-9_-]", "_", f"{run_id}-{pdf.stat().st_size}") + ".txt")
            if not cache.is_file():
                try:
                    import fitz
                    with fitz.open(pdf) as doc:
                        text = "\n".join(f"==p {i + 1}\n{page.get_text()}" for i, page in enumerate(doc))
                except Exception:
                    text = ""
                cache.parent.mkdir(parents=True, exist_ok=True)
                cache.write_text(text, encoding="utf-8")
            text = cache.read_text(encoding="utf-8")[:left]
            if text.strip():
                parts.append(f"### 필기: {pdf.name}\n{text}")
                left -= len(text)
    return "\n\n".join(parts)


def prompt_for(root: Path, s: dict, batch: list[dict], lectures: dict) -> tuple[str, list[Path]]:
    src = root / "source"
    figs = _read(src / "webapp" / "public" / "pastexam-figures" / "index.json", {})
    images, listing, rows = [], [], []
    for e in batch:
        item_id = e["pastExamItemId"]
        answers = e.get("answers") or []
        rows.append({
            "id": item_id, "year": e.get("yearLabel"), "number": e.get("numberLabel") or e.get("number"),
            "stem": e["stem"], "choices": e.get("choices") or [], "answers": answers,
            "answerMode": e.get("answerMode") or "one_of", "answerStatus": "key" if answers else "missing",
            "answerText": e.get("answerText"), "answerNote": e.get("answerNote")})
        paths = [src / "regions" / f"{item_id}.png"]
        paths += [src / "webapp" / "public" / "pastexam-figures" / f["file"] for f in figs.get(item_id, [])
                  if not f["file"].endswith("_q.png")]            # _q는 문항 전체 원본 — region과 같은 그림이다
        for path in paths:
            if path.is_file() and len(images) < MAX_IMAGES:
                images.append(path)
                listing.append(f"{len(images)}. {item_id}")
    lecs = [{"key": r, "title": (lectures.get(r) or {}).get("title", "")} for r in s["lectures"]]
    notes = notes_text(root, lectures, s["lectures"])
    text = "\n\n".join([
        TASK,
        "## 강의\n" + json.dumps(lecs, ensure_ascii=False),
        f"## 족보 단원\n{s.get('title', '')}",
        "## 그림 (첨부 순서 → 문항 id)\n" + ("\n".join(listing) or "없음"),
        "## 문항\n" + json.dumps(rows, ensure_ascii=False, indent=1),
        "## 필기 글\n" + (notes or "(이 PC에서 필기 글을 읽지 못했다 — 일반 의학 지식으로 쓰고 basisKind는 knowledge)"),
    ])
    return text, images


def accept(e: dict, row: dict) -> dict:
    """모델 답 한 칸 → jokbo-explain/1 한 칸. 계약에 안 맞으면 JokboSolveError."""
    n = len(e.get("choices") or [])
    missing = not (e.get("answers") or [])
    entry = {"text": (row.get("text") or "").strip(),
             "basis": {"kind": row.get("basisKind"), "pages": [p for p in row.get("basisPages") or [] if p > 0]},
             "answerCheck": "no-key" if missing else row.get("answerCheck")}
    if not missing and entry["answerCheck"] == "no-key":
        entry["answerCheck"] = "agree"
    if n:
        entry["choiceNotes"] = [str(x).strip() for x in row.get("choiceNotes") or []]
    if entry["basis"]["kind"] != "notes":
        entry["basis"]["pages"] = []
    if (row.get("caution") or "").strip():
        entry["caution"] = row["caution"].strip()
    if missing and row.get("proposedAnswers"):
        entry["proposedAnswers"] = sorted(set(row["proposedAnswers"]))
    validate_explain(entry, n, e["pastExamItemId"])
    return entry


def merge(root: Path, s: dict, batch: list[dict], rows: list[dict]) -> tuple[int, list[str]]:
    """받은 답을 explain/<세트>.json과 assign/<세트>.json에 얹는다. (받아들인 수, 거절 이유)."""
    by_id = {r.get("id"): r for r in rows if isinstance(r, dict)}
    path = root / "explain" / f"{s['id']}.json"
    have = _read(path, {})
    have.setdefault("_meta", {"schema": "jokbo-explain/1", "notes": ["runner.jokbo_solve_explain (Codex)"]})
    assign_path = root / "assign" / f"{s['id']}.json"
    assign = _read(assign_path, {})
    accepted, refused = 0, []
    for e in batch:
        item_id = e["pastExamItemId"]
        if item_id in have:
            continue                                   # 그 사이 사람·세션이 썼다
        row = by_id.get(item_id)
        if row is None:
            refused.append(f"{item_id}: 답이 없다")
            continue
        try:
            have[item_id] = accept(e, row)
        except JokboSolveError as error:
            refused.append(str(error))
            continue
        accepted += 1
        if len(s["lectures"]) > 1 and row.get("lecture") in s["lectures"] and item_id not in assign:
            assign[item_id] = row["lecture"]
    if accepted:
        jokbo_solve.write_json(path, have)
        if assign:
            jokbo_solve.write_json(assign_path, assign)
    return accepted, refused


def bump(root: Path, ids: list[str], why: str) -> None:
    path = root / FOLDER / "state.json"
    state = _read(path, {})
    for item_id in ids:
        state.setdefault("attempts", {})[item_id] = state.get("attempts", {}).get(item_id, 0) + 1
        state.setdefault("last", {})[item_id] = why[:300]
    jokbo_solve.write_json(path, state)


def running(root: Path) -> bool:
    lock = root / FOLDER / LOCK
    try:
        return time.time() - lock.stat().st_mtime < LOCK_STALE_SECONDS
    except OSError:
        return False


def work(runs_dir: Path, subject: str, max_calls: int | None = None, ask=None, log=print) -> dict:
    """해설이 빠진 문항을 다 물을 때까지 돈다. `ask(prompt, images, label) -> 응답 글`은 검사에서 바꿔 끼운다."""
    root = Path(runs_dir) / "_materials" / subject / "jokbo-solve"
    lock = root / FOLDER / LOCK
    lock.parent.mkdir(parents=True, exist_ok=True)
    if running(root):
        return {"skipped": "다른 해설 일꾼이 돌고 있다"}
    lock.unlink(missing_ok=True)
    try:
        os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
    except OSError:
        return {"skipped": "다른 해설 일꾼이 돌고 있다"}
    if ask is None:
        from studyez_llm import codex

        def ask(prompt, images, label):
            return codex.run(prompt, blind=True, model=codex.model_name(), timeout=TIMEOUT, label=label,
                             schema=SCHEMA, images=images)["text"]
    lectures = _read(root / "lectures.json", {})
    calls = accepted = 0
    stopped = ""
    try:
        while max_calls is None or calls < max_calls:
            if desktop_control.stopping(Path(runs_dir)) or desktop_control.decision(Path(runs_dir)):
                stopped = "러너 끄기·일시정지"
                break
            todo = pending(root)
            if not todo:
                break
            s, items = todo[0]
            batch = items[:BATCH]
            ids = [e["pastExamItemId"] for e in batch]
            prompt, images = prompt_for(root, s, batch, lectures)
            os.utime(lock)
            calls += 1
            label = f"족보 해설 {subject} {s['id']} {ids[0]}…({len(ids)})"
            try:
                rows = json.loads(ask(prompt, images, label)).get("items", [])
            except Exception as error:                 # 세션 실패·깨진 JSON
                why = f"{type(error).__name__}: {error}"
                log(f"  ✗ {label}: {why[:300]}", flush=True)
                if any(mark in why.lower() for mark in NOT_COUNTED):
                    stopped = "사용량 한도 — 다음 쓸기가 다시 띄운다"
                    break
                bump(root, ids, why)
                continue
            got, refused = merge(root, s, batch, rows)
            accepted += got
            left = [i for i in ids if i not in _read(root / "explain" / f"{s['id']}.json", {})]
            if left:
                bump(root, left, "; ".join(refused) or "답이 없다")
            log(f"  {label}: 해설 {got}/{len(ids)}" + (f" · 거절 {'; '.join(refused)[:200]}" if refused else ""),
                flush=True)
    finally:
        lock.unlink(missing_ok=True)
    return {"calls": calls, "accepted": accepted, "stopped": stopped, **counts(root)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m runner.jokbo_solve_explain")
    ap.add_argument("--runs", type=Path, required=True)
    ap.add_argument("--subject", required=True)
    ap.add_argument("--max-calls", type=int, default=None)
    a = ap.parse_args(argv)
    print(json.dumps(work(a.runs, a.subject, a.max_calls), ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
