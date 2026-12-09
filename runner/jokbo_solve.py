"""강의별 족보 풀이 자료(jokbo-solve/1)를 만든다.

입력은 amgi에서 이미 정리한 족보 세트다(`data/pastexam/pes_*.json` — 원문·정답표·
교수 구획·반복 연도·그림). 여기서 하는 일은 세 가지뿐이다.

1. 세트를 StudyEZ 강의(시간표 칸 id, 올해 필기의 run_id)에 붙인다.
2. 구획을 StudyEZ의 올해 교수로 다시 판정해 「같은 교수 → 다른 교수 → 미상」으로 세운다.
3. 해설을 얹는다. 해설은 `explain/<setId>.json`에 따로 두고 읽을 때만 합친다 —
   세트를 다시 만들어도 해설이 날아가지 않게 하려는 것이다(amgi와 같은 이유).

문항 원문·선지 순서·정답은 바꾸지 않는다. 족보 원문은 제3자 저작물이라 산출물은
git 밖(`runs/_materials/<과목>/jokbo-solve/`)에만 쓴다.

사용:
    python -m runner.jokbo_solve build
    python -m runner.jokbo_solve status        # 해설이 빠진 문항 수
    python -m runner.jokbo_solve pack <setId>  # 해설 작성용 입력 한 세트
    python -m runner.jokbo_solve check <setId> # 그 세트의 해설·소속만 검사
    python -m runner.jokbo_solve upload [--audience admin|all] [--only 18 "CBL 1"]
    (쓸기가 스스로 만든 과목은 --subject <과목>: runner.jokbo_solve_auto, docs/changes/2026-12-08-jokbo-solve-auto)
    (모든 명령에 --edition 2026-2 를 붙이면 감염과 면역 2차 판, --edition repro-1 이면 생식·성장·발달 1, research-1 이면 의학연구 1)
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import unicodedata
from pathlib import Path
from typing import Any

from studyez_contracts.jokbo import (
    SCHEMA,
    JokboSolveError,
    answer_status,
    validate_explain,
    validate_lecture,
)

REPO = Path(__file__).resolve().parents[1]
SUBJECT = "감염과 면역"
EDITION = "2026-1"
BLOCK = "감염과 면역 1차"
AMGI = Path.home() / "amgi"
# 판 → 블럭 이름 · 원천 폴더. 2차(2026-11-23)는 같은 족보 책의 2차 구역(119~183쪽)을 amgi 도구로 읽어
# amgi와 같은 꼴로 `jokbo-solve/source-2/`에 둔다(docs/changes/2026-11-23-infection-jokbo-2nd/build_source.py).
# 생식·성장·발달 1(2026-12-01)은 우리 족보 절단 판을 amgi 꼴로 옮긴 원천을 쓴다
# (docs/changes/2026-12-01-repro-jokbo-solve/build_source.py). 시간표 칸 제목이 강의 제목이라
# 「과목 N」으로 못 찾으므로 원천의 `data/events.json`(세트 키 = 시간표 칸 run_id → 칸 id)으로 붙인다.
EDITIONS = {
    "2026-1": {"block": "감염과 면역 1차", "source": None},
    "2026-2": {"block": "감염과 면역 2차", "source": "source-2"},
    "repro-1": {"block": "생식·성장·발달 1", "source": "source", "subject": "생식성장발달 1"},
    "research-1": {"block": "의학연구 1", "source": "source", "subject": "의학연구 1"},
}
AUTO = "auto"   # 쓸기가 스스로 만드는 판(runner.jokbo_solve_auto). 과목마다 하나, 폴더는 <과목>/jokbo-solve/auto


def manual_subjects() -> set[str]:
    """사람이 판을 만들어 둔 과목. 쓸기는 이 과목의 풀이 자료를 건드리지 않는다."""
    return {e.get("subject", SUBJECT) for name, e in EDITIONS.items() if not e.get("auto")}


def register_auto(subject: str) -> str:
    """쓸기가 만드는 판을 그 과목 것으로 맞춘다(한 번에 한 과목). 손으로 만든 판이 있는 과목은 거절한다."""
    if subject in manual_subjects():
        raise ValueError(f"{subject}: 손으로 만든 판이 있다 — --edition 으로 그 판을 쓴다")
    EDITIONS[AUTO] = {"block": subject, "source": "source", "subject": subject, "auto": True}
    return AUTO


TIMETABLE = REPO / "data" / "timetable" / "2026_본1_2학기_시간표.json"
NOTES = Path.home() / "SynologyDrive" / SUBJECT / "필기" / "2026"


def edition_subject(edition: str) -> str:
    return EDITIONS[edition].get("subject", SUBJECT)


def edition_notes(edition: str) -> Path:
    return Path.home() / "SynologyDrive" / edition_subject(edition) / "필기" / "2026"


def default_root(subject: str = SUBJECT) -> Path:
    # worktree 안에서 돌려도 산출물은 원래 저장소의 runs/에 쌓는다 — worktree는 지워진다.
    repo = REPO
    for parent in REPO.parents:
        if parent.name == "worktrees" and parent.parent.name == ".claude":
            repo = parent.parent.parent
            break
    else:
        # 저장소 옆 폴더 worktree(../Study_EZ_<작업>)도 원래 저장소로: .git 파일이 가리키는 공용 git 폴더의 부모.
        dotgit = REPO / ".git"
        if dotgit.is_file():
            m = re.match(r"gitdir:\s*(.+)", dotgit.read_text(encoding="utf-8").strip())
            common = Path(m.group(1)).resolve().parents[1] if m else None
            if common is not None and common.name == ".git":
                repo = common.parent
    return repo / "runs" / "_materials" / subject / "jokbo-solve"


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    tmp.replace(path)


# ─────────────────────────────────────────────── 강의 붙이기

_EVENT = re.compile(r"^감염과 면역 (\d+|CBL \d+|TBL \d+|실습 \d+)$")
_RUN_ID = re.compile(r"^\[(\d{6})_(\d{1,2})\]")
# 강의 번호가 없는 세트(족보의 CBL·TBL·실습 단원). (붙일 시간표 칸, 세트 제목에 있어야 할 글자).
# 0g는 족보 제목이 「TBL2」지만 42문항 전부 위장관·피부연조직·요로감염·폐렴이다 — 올해 그 주제는
# 「TBL 1」(11/3)이고 「TBL 2」는 심내막염·중추신경계감염이다. 제목이 아닌 내용으로 붙인다(2026-11-13 해설 작성 중 확인).
_SPECIAL = {"0a": ("CBL 1", "CBL 1"), "0b": ("CBL 2", "CBL 2"), "0c": ("CBL 3", "CBL 3"),
            "0e": ("실습 1", "실습"), "0g": ("TBL 1", "TBL2")}


def timetable_events(path: Path, keyed: Path | None = None) -> dict[str, dict]:
    """세트 키 → 시간표 칸. `keyed`(원천의 events.json)가 있으면 그 표로 붙인다 — 키는 칸의 run_id,
    값에 `title`(강의 제목)·`group`(TBL처럼 분반이라 올해 교수가 하나로 서지 않는 칸)."""
    if keyed is not None and keyed.exists():
        by_id = {e["id"]: e for e in read_json(path)}
        return {key: {**by_id[v["eventId"]], "_title": v.get("title"), "_group": bool(v.get("group")),
                      "_also": [by_id[e] for e in v.get("also", [])]}
                for key, v in read_json(keyed).items()}
    out = {}
    for e in read_json(path):
        m = _EVENT.match(e.get("title", ""))
        if m:
            out[m.group(1)] = e
    return out


def topic_of(event: dict) -> str:
    lines = [ln.strip() for ln in event.get("details", "").splitlines() if ln.strip()]
    prof = event.get("professor", "").strip()
    if lines and prof and lines[-1] == prof:
        lines = lines[:-1]
    return " ".join(lines)


def run_id_of(pdf: str | None) -> str | None:
    m = _RUN_ID.match(pdf or "")
    return f"{m.group(1)}_{int(m.group(2)):02d}" if m else None


def event_run_id(ev: dict) -> str:
    """시간표 칸의 run_id. 교시는 시작 시각 − 8이다(09:00 → 01, 13:00 → 05) — 필기 파일명과 같은 규칙."""
    y, m, d = ev["date"].split("-")
    return f"{y[2:]}{m}{d}_{int(ev['startTime'][:2]) - 8:02d}"


_NOTE = re.compile(r"^\[(\d{6})_(\d{1,2})\][^(]*\(([^)]*)\)")
_NAMES = re.compile(r"^[가-힣]{2,4}(?:\s*[,，]\s*[가-힣]{2,4})*$")


def _note_professor_text(name: str, first: str) -> str:
    """파일명의 괄호 가운데 교수 이름 꼴인 마지막 것. 제목에 괄호가 있는 강의
    (「유전질환의 유전양식(I) 멘델성 유전질환(박찬욱)」)에서 「I」를 교수로 읽지 않게. 없으면 첫 괄호(예전 동작)."""
    stem = name.rsplit("_", 1)[0] if "_" in name[10:] else name
    names = [g.strip() for g in re.findall(r"\(([^()]*)\)", stem) if _NAMES.match(g.strip())]
    return names[-1] if names else first


def note_professors(notes_dir: Path | None) -> dict[str, list[str]]:
    """올해 필기 파일명에서 run_id → 교수. 파일명이 정본이다(족보 정책: 실제 올해 필기 파일명 우선)."""
    out: dict[str, list[str]] = {}
    if not notes_dir or not notes_dir.is_dir():
        return out
    for f in sorted(notes_dir.iterdir()):
        m = _NOTE.match(unicodedata.normalize("NFC", f.name))
        if m:
            text = _note_professor_text(unicodedata.normalize("NFC", f.name), m.group(3))
            profs = [p.strip() for p in re.split(r"[,，]", text) if p.strip()]
            out.setdefault(f"{m.group(1)}_{int(m.group(2)):02d}", profs)
    return out


def lecture_info(key: str, events: dict[str, dict], notes: dict[str, list[str]],
                 lecture_map: dict[str, dict]) -> dict:
    ev = events[key]
    run_id = event_run_id(ev)
    lm = lecture_map.get(f"L{int(key):02d}") if key.isdigit() else None
    if lm and run_id_of(lm.get("pdf")) not in (None, run_id):
        raise ValueError(f"run_id 불일치 {key}: 시간표 {run_id} / amgi {lm.get('pdf')}")
    if ev.get("_group") or ("_group" not in ev and not key.isdigit()):
        # CBL·TBL·실습은 분반마다 교수가 달라 「올해 교수」가 하나로 서지 않는다.
        profs, source = [], "none"
    elif run_id in notes:
        profs, source = notes[run_id], "notes"
    elif lm and run_id_of(lm.get("pdf")) and lm.get("professor"):
        profs, source = [p.strip() for p in lm["professor"].split(",") if p.strip()], "notes"
    elif ev.get("professor", "").strip():
        profs, source = [p.strip() for p in re.split(r"[,\s]+", ev["professor"]) if p.strip()], "timetable"
    else:
        profs, source = [], "none"
    return {
        "eventId": ev["id"], "runId": run_id, "number": key, "title": ev.get("_title") or topic_of(ev),
        "date": ev["date"], "currentProfessors": profs, "professorSource": source,
    }


def set_targets(s: dict, events: dict[str, dict]) -> list[str]:
    if s["lectures"]:
        return [str(n) for n in s["lectures"] if str(n) in events]
    special = _SPECIAL.get(s["ref"])
    if special and special[1] in (s.get("title") or "") and special[0] in events:
        return [special[0]]
    return []


# ─────────────────────────────────────────────── 문항

def figures_index(fig_dir: Path) -> dict[str, list[dict]]:
    path = fig_dir / "index.json"
    return read_json(path) if path.exists() else {}


def load_explain(dirs: list[tuple[Path, str]], set_id: str) -> dict[str, dict]:
    """앞의 폴더가 이긴다. StudyEZ 해설이 있으면 amgi 해설은 쓰지 않는다."""
    merged: dict[str, dict] = {}
    for d, source in reversed(dirs):
        path = d / f"{set_id}.json"
        if not path.exists():
            continue
        for item_id, x in read_json(path).items():
            if item_id.startswith("_"):
                continue
            merged[item_id] = {**x, "source": source}
    return merged


def load_assign(assign_dir: Path, s: dict, problems: list[str]) -> dict[str, list[str]]:
    """여러 강의를 묶은 세트(7-8, 25-28)의 문항별 소속. 없거나 틀린 문항은 묶음 전체에 남긴다."""
    path = assign_dir / f"{s['id']}.json"
    if len(s["lectures"]) < 2 or not path.exists():
        return {}
    allowed = {str(n) for n in s["lectures"]}
    out = {}
    for item_id, v in read_json(path).items():
        keys = [str(x) for x in (v if isinstance(v, list) else [v])]
        if keys and set(keys) <= allowed:
            out[item_id] = keys
        else:
            problems.append(f"소속 무시 {item_id}: {v}")
    return out


FIX_KEYS = {"note", "evidence", "stemReplace", "choices", "answers", "answerMode", "allCorrect", "figures", "moveTo"}


def load_fixes(fix_dir: Path, set_id: str, problems: list[str]) -> dict[str, dict]:
    """원천의 오류 교정. 문항마다 무엇을(`note`) 무엇을 근거로(`evidence`, 원본 PDF 쪽) 고쳤는지 적는다.

    amgi 원천 파일은 고치지 않는다 — 원천을 다시 만들어도 교정이 남도록 따로 두고 읽을 때 얹는다.
    """
    path = fix_dir / f"{set_id}.json"
    if not path.exists():
        return {}
    out = {}
    for item_id, f in read_json(path).items():
        if item_id.startswith("_"):
            continue
        bad = set(f) - FIX_KEYS
        if bad or not f.get("note") or not f.get("evidence"):
            problems.append(f"교정 무시 {item_id}: note·evidence 필수, 모르는 키 {sorted(bad)}")
            continue
        out[item_id] = f
    return out


def figure_entry(name: str, figs_by_name: dict[str, dict], fix_fig_dir: Path) -> dict | None:
    if name in figs_by_name:
        return figs_by_name[name]
    path = fix_fig_dir / name
    if not path.exists():
        return None
    try:
        import fitz  # PyMuPDF — 저장소가 이미 쓴다
        pix = fitz.Pixmap(str(path))
        return {"file": name, "w": pix.width, "h": pix.height}
    except Exception:
        return {"file": name}


def from_amgi_explain(x: dict) -> dict:
    """amgi 해설(explanation·choiceNotes·caution)을 jokbo-explain/1 꼴로."""
    if "text" in x:
        return x
    return {"text": x.get("explanation", ""), "choiceNotes": x.get("choiceNotes"),
            "caution": x.get("caution"), "basis": {"kind": "notes"},
            "answerCheck": "agree", "source": x.get("source", "amgi")}


def apply_fix(e: dict, fix: dict | None, figs: dict, figs_by_name: dict, fix_fig_dir: Path,
              problems: list[str]) -> tuple[dict, list[dict], dict]:
    """교정을 얹은 원천 문항, 그림, 교정 기록."""
    figures = list(figs.get(e["pastExamItemId"], []))
    if not fix:
        return e, figures, {}
    e = dict(e)
    record: dict[str, Any] = {"correctionNote": fix["note"], "correctionEvidence": fix["evidence"]}
    for a, b in fix.get("stemReplace", []):
        if a not in e["stem"] and a not in (e.get("sharedPrompt") or ""):
            # 절단기가 보기 줄 앞 줄바꿈을 남긴 뒤(2026-12-09-jokbo-cut-linebreaks) 다시 자른 판에서는
            # 공백으로 적어 둔 교정 글자가 줄바꿈을 걸칠 수 있고, 낱말 가운데서 넘긴 줄을 붙인 뒤
            # (2026-12-09-jokbo-cut-wordwrap, 「고르시 오」→「고르시오」)에는 그 공백이 없다. 공백 차이만 너그럽게 본다.
            loose = re.compile(r"\s*".join(map(re.escape, a.split())))
            hit = loose.search(e["stem"]) or loose.search(e.get("sharedPrompt") or "")
            if hit and a.split():
                a = hit.group(0)
            else:
                problems.append(f"교정 글자 없음 {e['pastExamItemId']}: «{a}»")
        e["stem"] = e["stem"].replace(a, b)
        if e.get("sharedPrompt"):
            e["sharedPrompt"] = e["sharedPrompt"].replace(a, b)
    if "choices" in fix:
        e["choices"] = list(fix["choices"])
        e.pop("choiceStyles", None)
    if "answers" in fix or "allCorrect" in fix:
        old = list(e.get("answers") or ([] if e.get("answer") is None else [e["answer"]]))
        if "answers" in fix:
            e["answers"] = list(fix["answers"])
            e["answer"] = fix["answers"][0] if fix["answers"] else None
            e.pop("answerText", None)
        if "answerMode" in fix:
            e["answerMode"] = fix["answerMode"]
        if "allCorrect" in fix:
            e["allCorrect"] = bool(fix["allCorrect"])
        if old != e.get("answers"):
            record["originalAnswers"] = old
    if "figures" in fix:
        figures = []
        for name in fix["figures"]:
            entry = figure_entry(name, figs_by_name, fix_fig_dir)
            if entry is None:
                problems.append(f"교정 그림 없음 {e['pastExamItemId']}: {name}")
            else:
                figures.append(entry)
    return e, figures, record


def convert_item(e: dict, set_id: str, figs: dict, explain: dict, problems: list[str],
                 fix: dict | None = None, figs_by_name: dict | None = None, fix_fig_dir: Path | None = None) -> dict:
    e, figures, record = apply_fix(e, fix, figs, figs_by_name or {}, fix_fig_dir or Path("."), problems)
    answers = list(e.get("answers") or ([] if e.get("answer") is None else [e["answer"]]))
    all_correct = bool(e.get("allCorrect")) or (e.get("answerText") or "").replace(" ", "") in ("전원정답", "모두정답")
    if all_correct:
        answers = []
    choices = list(e.get("choices") or [])
    # 주관식(선지 없는 서술·계산, 2026-12-08): 답안지 답 글을 answerText로 싣는다. 채점은 하지 않는다(missing).
    answer_text = (e.get("answerText") or "").strip() if not choices and not all_correct else ""
    # 답안지 답이 선지 밖이면(0e 037: 선지 4개에 답 5) 답이 없는 것으로 둔다. 원문 답은 answerNote에 남긴다.
    note = e.get("answerNote")
    if any(not 1 <= a <= len(choices) for a in answers) or (not answers and not all_correct and not answer_text
                                                             and e.get("answerText")):
        raw = ",".join(map(str, answers)) or e.get("answerText")
        note = " ".join(x for x in [note, f"답안지 답 «{raw}»이 선지 범위 밖이라 채점하지 않는다."] if x)
        problems.append(f"{e['pastExamItemId']}: 답안지 답 {raw} / 선지 {len(choices)}개")
        answers = []
    mode = e.get("answerMode") or "one_of"
    item = {
        "id": e["pastExamItemId"],
        "setId": set_id,
        "year": e["year"],
        "yearLabel": e.get("yearLabel") or str(e["year"]),
        "number": e["number"],
        "sharedPrompt": e.get("sharedPrompt"),
        "stem": e["stem"],
        "choices": choices,
        "choiceStyles": e.get("choiceStyles"),
        "answers": answers,
        "answerMode": mode,
        "selectCount": e.get("selectCount") or (len(answers) if mode == "all_of" else 1),
        "answerStatus": answer_status(answers, mode, all_correct),
        "allCorrect": all_correct,
        "answerNote": note,
        "answerText": answer_text or None,
        "verification": "corrected" if record else e.get("verification", "pending"),
        "correctionNote": " ".join(x for x in [e.get("correctionNote"), record.get("correctionNote")] if x) or None,
        "correctionEvidence": record.get("correctionEvidence"),
        "originalAnswers": record.get("originalAnswers"),
        "repeatYears": e.get("repeatYears"),
        "figures": figures,
        "explanation": None,
    }
    x = explain.get(item["id"])
    if x:
        x = from_amgi_explain(x)
        x = {k: v for k, v in x.items() if v is not None}
        if item["answerStatus"] == "missing":
            x["answerCheck"] = "no-key"
        else:
            x.pop("proposedAnswers", None)
        try:
            validate_explain(x, len(choices), item["id"])
            item["explanation"] = x
        except JokboSolveError as err:
            problems.append(f"해설 무시 {err}")
    return {k: v for k, v in item.items() if v is not None or k == "explanation"}


# ─────────────────────────────────────────────── 구획

def section_kind(professors: list[str], current: list[str]) -> str:
    if not professors or not current:
        return "unknown"
    return "same" if set(professors) & set(current) else "other"


def item_professors(s: dict, item_id: str) -> list[str]:
    """원천 세트 안에서 그 문항이 속한 교수 구획의 교수."""
    groups = s.get("groups") or [{"professors": s.get("professors") or [], "from": 0, "count": len(s["items"])}]
    for g in groups:
        if any(e["pastExamItemId"] == item_id for e in s["items"][g["from"]:g["from"] + g["count"]]):
            return list(g.get("professors") or [])
    return []


def year_professors(sets: list[dict], year: str) -> list[str] | None:
    """옮겨 온 문항의 출제 교수 — 옮겨 간 강의의 세트에서 같은 해 구획의 교수. 모르면 None."""
    for s in sets:
        for g in s.get("groups") or []:
            if year in (g.get("years") or []):
                return list(g.get("professors") or [])
    return None


def build_sections(entries: list[tuple[dict, list[str]]], current: list[str]) -> list[dict]:
    """entries = [(문항, 그 해 출제 교수)]. 올해 교수로 다시 판정해 같은 교수 → 다른 교수 → 미상."""
    by_key: dict[tuple, dict] = {}
    pos = {it["id"]: i for i, (it, _) in enumerate(entries)}
    year_of = {it["id"]: it["yearLabel"] for it, _ in entries}
    for it, profs in entries:
        key = (section_kind(profs, current), tuple(profs))
        sec = by_key.setdefault(key, {"kind": key[0], "professors": list(profs), "years": [], "itemIds": [],
                                      "setIds": []})
        sec["itemIds"].append(it["id"])
        for y in it.get("years") or [it["yearLabel"]]:
            if y not in sec["years"]:
                sec["years"].append(y)
        if it["setId"] not in sec["setIds"]:
            sec["setIds"].append(it["setId"])
    order = {"same": 0, "other": 1, "unknown": 2}
    for sec in by_key.values():
        sec["years"].sort(reverse=True)
        sec["setIds"].sort()
        # 구획 안에서도 최신 연도부터. 같은 해는 원천 순서를 유지한다.
        rank = {y: i for i, y in enumerate(sec["years"])}
        sec["itemIds"].sort(key=lambda i: (rank[year_of[i]], pos[i]))
    return sorted(by_key.values(), key=lambda x: (order[x["kind"]], [-int(y[:4]) for y in x["years"][:1]]))


# ─────────────────────────────────────────────── 중복·변형 (2026-11-13 사용자 지시)
#
# 족보에는 해마다 같은 문제가 다시 나온다. 외우는 것이 목적이라 같은 문제를 여러 번 풀 이유가 없다.
#   중복  발문이 거의 같고(유사도 ≥ DUP_STEM) 선지 집합이 같다 → 한 문제로 합치고 출제 연도를 모두 단다.
#   변형  발문이 거의 같고 선지가 한두 개만 다르다 → 따로 두되 같은 `variantGroup`으로 묶어 이어서 낸다.
#   애매  유사도가 REVIEW_STEM~DUP_STEM, 또는 합친 문제의 연도별 답안지 답이 다르다 → review-duplicates.json.
# 반복 출제 자체가 중요도 신호라 연도는 버리지 않는다(`years`, `mergedFrom`).

DUP_STEM = 0.9
REVIEW_STEM = 0.8


def _norm(text: str) -> str:
    return re.sub(r"\s+", "", text or "").lower()


def _similar(a: dict, b: dict) -> float:
    import difflib
    x, y = _norm((a.get("sharedPrompt") or "") + a["stem"]), _norm((b.get("sharedPrompt") or "") + b["stem"])
    return difflib.SequenceMatcher(None, x, y).ratio() if x and y else 0.0


def _choice_set(it: dict) -> set[str]:
    return {_norm(c) for c in it["choices"] if _norm(c)}


def _primary_rank(it: dict) -> tuple:
    # 답안지 답이 있는 쪽, 그다음 최신 연도가 대표가 된다(해설도 대표의 것).
    return (it["answerStatus"] == "missing", -int(it["yearLabel"][:4]), it["yearLabel"], it["id"])


def _mapped_answers(src: dict, dest: dict) -> list[int]:
    """src 문항의 답을 dest의 선지 번호로 옮긴다. 선지 순서가 다르거나 괄호·오타만 다른 해가 있어
    글자가 가장 비슷한 선지로 잇는다(유사도 0.6 미만이면 0 — 옮길 수 없음)."""
    import difflib
    dest_norm = [_norm(c) for c in dest["choices"]]
    out = []
    for a in src["answers"]:
        if not 1 <= a <= len(src["choices"]):
            continue
        want = _norm(src["choices"][a - 1])
        scores = [difflib.SequenceMatcher(None, want, d).ratio() for d in dest_norm]
        best = max(range(len(scores)), key=scores.__getitem__) if scores else -1
        out.append(best + 1 if best >= 0 and scores[best] >= 0.6 else 0)
    return sorted(out)


def load_dup_decisions(path: Path, problems: list[str]) -> dict[frozenset, str]:
    """사람(또는 검토 세션)이 정한 쌍별 판정. `[{"ids": [a, b], "decision": "duplicate|variant|distinct", "note": …}]`.

    기계 판정보다 앞선다. 애매한 쌍(review-duplicates.json)을 정하거나 기계가 잘못 합친 쌍을 떼는 데 쓴다.
    """
    rows = read_json(path) if path.exists() else []
    # 세트마다 따로 쓴 판정(dup-decisions/<setId>.json, 여러 작성자가 동시에 쓸 때)도 함께 읽는다.
    extra = path.parent / "dup-decisions"
    if extra.is_dir():
        for f in sorted(extra.glob("*.json")):
            rows += read_json(f)
    out = {}
    for row in rows:
        ids, decision = row.get("ids") or [], row.get("decision")
        if len(ids) != 2 or decision not in ("duplicate", "variant", "distinct") or not row.get("note"):
            problems.append(f"중복 판정 무시 {ids}: ids 둘·decision·note 필수")
            continue
        out[frozenset(ids)] = decision
    return out


def merge_duplicates(entries: list[tuple[dict, list[str]]], current: list[str],
                     decisions: dict[frozenset, str] | None = None) -> tuple[list[tuple[dict, list[str]]], list[dict]]:
    """강의 한 편 안에서 중복을 합치고 변형을 묶는다. (새 entries, 사람이 볼 애매한 쌍)."""
    decisions = decisions or {}
    n = len(entries)
    parent = list(range(n))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    review: list[dict] = []
    variant_pairs: list[tuple[int, int]] = []
    for a in range(n):
        for b in range(a + 1, n):
            x, y = entries[a][0], entries[b][0]
            decided = decisions.get(frozenset((x["id"], y["id"])))
            if decided == "duplicate":
                parent[find(b)] = find(a)
                continue
            if decided == "variant":
                variant_pairs.append((a, b))
                continue
            if decided == "distinct" or not x["choices"] or not y["choices"]:
                continue
            r = _similar(x, y)
            if r < REVIEW_STEM:
                continue
            sx, sy = _choice_set(x), _choice_set(y)
            common = len(sx & sy)
            if r >= DUP_STEM and sx == sy and len(x["choices"]) == len(y["choices"]):
                parent[find(b)] = find(a)
            elif r >= DUP_STEM and common >= 3 and len(sx ^ sy) <= 4:
                variant_pairs.append((a, b))
            elif common >= 3:
                review.append({"kind": "similar", "stemSimilarity": round(r, 3), "ids": [x["id"], y["id"]],
                               "commonChoices": common})

    groups: dict[int, list[int]] = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(i)

    out: list[tuple[dict, list[str]]] = []
    new_index: dict[int, int] = {}
    for members in sorted(groups.values(), key=lambda m: min(m)):
        copies = sorted((entries[i] for i in members), key=lambda e: _primary_rank(e[0]))
        primary, profs = copies[0]
        for i in members:
            new_index[i] = len(out)
        if len(copies) == 1:
            out.append((primary, profs))
            continue
        merged = dict(primary)
        others = []
        conflict = False
        for it, its_profs in copies[1:]:
            mapped = _mapped_answers(it, primary)
            if it["answerStatus"] != "missing" and primary["answerStatus"] != "missing" and mapped != sorted(primary["answers"]):
                conflict = True
            others.append({"id": it["id"], "setId": it["setId"], "yearLabel": it["yearLabel"], "number": it["number"],
                           "answers": mapped, "professors": its_profs})
        merged["mergedFrom"] = others
        merged["years"] = sorted({c[0]["yearLabel"] for c in copies}, reverse=True)
        if conflict:
            merged["keyConflict"] = True
            review.append({"kind": "key-conflict", "ids": [c[0]["id"] for c in copies],
                           "answers": {c[0]["id"]: c[0]["answers"] for c in copies}})
        # 같은 교수가 낸 해가 하나라도 있으면 같은 교수 구획에 둔다.
        same = next((p for _, p in copies if section_kind(p, current) == "same"), None)
        out.append((merged, same if same is not None else profs))

    # 변형 묶음: 합친 뒤의 번호로 다시 엮는다.
    vparent = list(range(len(out)))

    def vfind(i: int) -> int:
        while vparent[i] != i:
            vparent[i] = vparent[vparent[i]]
            i = vparent[i]
        return i

    for a, b in variant_pairs:
        ia, ib = new_index[a], new_index[b]
        if ia != ib:
            vparent[vfind(ib)] = vfind(ia)
    vgroups: dict[int, list[int]] = {}
    for i in range(len(out)):
        vgroups.setdefault(vfind(i), []).append(i)
    for members in vgroups.values():
        if len(members) < 2:
            continue
        gid = "v-" + min(out[i][0]["id"] for i in members)
        for i in members:
            item, profs = out[i]
            out[i] = ({**item, "variantGroup": gid}, profs)
    return out, review


# ─────────────────────────────────────────────── 빌드

def edition_source(root: Path, edition: str, amgi: Path) -> Path:
    """그 판의 원천(amgi 꼴) 폴더. 1차는 amgi 저장소, 2차는 jokbo-solve/source-2."""
    sub = EDITIONS[edition]["source"]
    return root / sub if sub else amgi


def build(amgi: Path, root: Path, timetable: Path, notes_dir: Path | None = None, edition: str = EDITION) -> dict:
    block = EDITIONS[edition]["block"]
    subject = edition_subject(edition)
    src = amgi / "data" / "pastexam"
    fig_src = amgi / "webapp" / "public" / "pastexam-figures"
    events = timetable_events(timetable, amgi / "data" / "events.json")
    notes = note_professors(notes_dir)
    lecture_map = {l["id"]: l for l in read_json(amgi / "data" / "lecture-map.json")["lectures"]}
    figs = figures_index(fig_src)
    explain_dirs = [(root / "explain", "studyez"), (src / "explain", "amgi")]
    out = root / edition
    problems: list[str] = []

    sets = [read_json(src / m["file"]) if (src / m["file"]).exists() else read_json(src / Path(m["file"]).name)
            for m in read_json(src / "index.json")["sets"]]
    figs_by_name = {f["file"]: f for fl in figs.values() for f in fl}
    fix_fig_dir = root / "fixes" / "figures"
    targets_of = {s["id"]: set_targets(s, events) for s in sets}
    sets_of_lecture: dict[str, list[dict]] = {}
    for s in sets:
        for key in targets_of[s["id"]]:
            sets_of_lecture.setdefault(key, []).append(s)

    per_lecture: dict[str, list[tuple[dict, list[str]]]] = {}
    unattached = []
    for s in sets:
        explain = load_explain(explain_dirs, s["id"])
        fixes = load_fixes(root / "fixes", s["id"], problems)
        targets = targets_of[s["id"]]
        assign = load_assign(root / "assign", s, problems)
        placed = 0
        for e in s["items"]:
            fix = fixes.get(e["pastExamItemId"])
            it = convert_item(e, s["id"], figs, explain, problems, fix, figs_by_name, fix_fig_dir)
            if fix and fix.get("moveTo"):
                dest = [str(k) for k in fix["moveTo"]]
                if any(k not in events for k in dest):
                    problems.append(f"교정 이동 대상 없음 {it['id']}: {dest}")
                    dest = [k for k in dest if k in events]
                it["movedFrom"] = s["id"]
                for key in dest:
                    profs = year_professors(sets_of_lecture.get(key, []), it["yearLabel"])
                    # 옮겨 간 강의의 세트에 그 해 구획이 없으면 문항 자신의 교수(원천 세트 구획)를 쓴다. 안 그러면 알고 있는
                    # 교수가 「미상」으로 떨어진다 — 의학연구 1 2019 13~15번(박병주)이 연구설계-5 칸에서 그랬다(2026-12-08).
                    if profs is None:
                        profs = item_professors(s, it["id"])
                    per_lecture.setdefault(key, []).append((it, profs or []))
                    placed += 1
                continue
            for key in targets:
                if key in assign.get(it["id"], targets):
                    per_lecture.setdefault(key, []).append((it, item_professors(s, it["id"])))
                    placed += 1
        if not placed:
            unattached.append({"setId": s["id"], "title": s.get("title"), "items": len(s["items"])})

    if out.exists():
        shutil.rmtree(out)
    (out / "lectures").mkdir(parents=True)
    used_figs: set[str] = set()
    index = []
    dup_review: list[dict] = []
    dup_decisions = load_dup_decisions(root / "duplicates.json", problems)
    for key, entries in sorted(per_lecture.items(), key=lambda kv: (not kv[0].isdigit(), int(kv[0]) if kv[0].isdigit() else 0, kv[0])):
        lec = lecture_info(key, events, notes, lecture_map)
        entries, review = merge_duplicates(entries, lec["currentProfessors"], dup_decisions)
        if review:
            dup_review.append({"lecture": lec["number"], "eventId": lec["eventId"], "pairs": review})
        sections = build_sections(entries, lec["currentProfessors"])
        items_by_id = {it["id"]: it for it, _ in entries}
        ordered = [items_by_id[i] for sec in sections for i in sec["itemIds"]]
        used = {it["setId"] for it in ordered}
        src_sets = [s for s in sets if s["id"] in used]
        shared = [s["id"] for s in src_sets if len(s["lectures"]) > 1]
        doc = {
            "schema": SCHEMA, "subject": subject, "block": block, "edition": edition,
            "lecture": lec,
            "sources": [{"setId": s["id"], "ref": s["ref"], "title": s.get("title"),
                         "lectures": [str(n) for n in s["lectures"]]} for s in src_sets],
            "sharedSets": shared,
            "sections": sections,
            "items": ordered,
        }
        validate_lecture(doc)
        write_json(out / "lectures" / f"{lec['eventId']}.json", doc)
        for it in ordered:
            used_figs.update(f["file"] for f in it.get("figures", []))
        count = {k: sum(len(s["itemIds"]) for s in sections if s["kind"] == k) for k in ("same", "other", "unknown")}
        row = {
            "items": len(ordered), **{f"{k}Items": v for k, v in count.items()},
            "explained": sum(1 for it in ordered if it["explanation"]),
            "merged": sum(len(it.get("mergedFrom", [])) for it in ordered),
            "variants": sum(1 for it in ordered if it.get("variantGroup")),
            "missingAnswers": sum(1 for it in ordered if it["answerStatus"] == "missing"),
            "doubts": sum(1 for it in ordered if (it["explanation"] or {}).get("answerCheck") == "doubt"),
            "figures": sum(len(it.get("figures", [])) for it in ordered),
            "sharedSets": shared,
        }
        index.append({**lec, "file": f"lectures/{lec['eventId']}.json", **row})
        # 한 강의가 시간표에서 두 칸(1시간째·2시간째)이면 둘째 칸에도 같은 문서를 둔다. 문항 id가 같아
        # 풀이 기록·오답노트는 두 칸이 함께 쓴다. 서버가 lecture.eventId와 경로를 맞춰 보므로 그 칸만 바꾼다(2026-12-08).
        for ev in events[key].get("_also", []):
            alt = {**lec, "eventId": ev["id"], "runId": event_run_id(ev), "date": ev["date"], "alsoOf": lec["eventId"]}
            alt_doc = {**doc, "lecture": alt}
            validate_lecture(alt_doc)
            write_json(out / "lectures" / f"{ev['id']}.json", alt_doc)
            index.append({**alt, "file": f"lectures/{ev['id']}.json", **row})

    (out / "figures").mkdir()
    for name in sorted(used_figs):
        shutil.copy2(fig_src / name if (fig_src / name).exists() else fix_fig_dir / name, out / "figures" / name)

    items_total = sum(len(s["items"]) for s in sets)
    summary = {
        "schema": "jokbo-solve-index/1", "subject": subject, "block": block, "edition": edition,
        "source": {"amgi": str(src), "timetable": timetable.name},
        "lectures": index,
        "unattachedSets": unattached,
        "totals": {
            "sets": len(sets), "items": items_total,
            "explained": len({it["id"] for es in per_lecture.values() for it, _ in es if it["explanation"]}),
            "corrected": len({it["id"] for es in per_lecture.values() for it, _ in es if it["verification"] == "corrected"}),
            "figures": len(used_figs),
        },
        "problems": sorted(set(problems)),
    }
    write_json(out / "index.json", summary)
    write_json(out / "review-duplicates.json", dup_review)
    return summary


def status(amgi: Path, root: Path) -> dict:
    src = amgi / "data" / "pastexam"
    rows = []
    for m in read_json(src / "index.json")["sets"]:
        s = read_json(src / Path(m["file"]).name)
        explain = load_explain([(root / "explain", "studyez"), (src / "explain", "amgi")], s["id"])
        missing = [e["pastExamItemId"] for e in s["items"] if e["pastExamItemId"] not in explain]
        rows.append({"setId": s["id"], "items": len(s["items"]), "missing": len(missing)})
    return {"sets": rows, "missing": sum(r["missing"] for r in rows),
            "items": sum(r["items"] for r in rows)}


def _fixed_items(amgi: Path, root: Path, set_id: str, problems: list[str], with_explain: bool) -> tuple[dict, list[dict], dict]:
    src = amgi / "data" / "pastexam"
    s = read_json(src / f"{set_id}.json")
    figs = figures_index(amgi / "webapp" / "public" / "pastexam-figures")
    figs_by_name = {f["file"]: f for fl in figs.values() for f in fl}
    fixes = load_fixes(root / "fixes", set_id, problems)
    explain = load_explain([(root / "explain", "studyez")], set_id) if with_explain else {}
    items = [convert_item(e, set_id, figs, explain, problems, fixes.get(e["pastExamItemId"]), figs_by_name,
                          root / "fixes" / "figures") for e in s["items"]]
    return s, items, fixes


def check(amgi: Path, root: Path, set_id: str) -> dict:
    """한 세트의 해설·소속·교정만 검사한다. 빌드 폴더를 건드리지 않아 여러 작성자가 동시에 돌려도 된다."""
    problems: list[str] = []
    s, items, fixes = _fixed_items(amgi, root, set_id, problems, True)
    explain = load_explain([(root / "explain", "studyez")], set_id)
    assign = load_assign(root / "assign", s, problems)
    missing = [it["id"] for it in items if not it["explanation"]]
    unknown = sorted((set(explain) | set(fixes)) - {it["id"] for it in items})
    unassigned = [it["id"] for it in items if len(s["lectures"]) > 1 and it["id"] not in assign
                  and not (fixes.get(it["id"]) or {}).get("moveTo")]
    return {"setId": set_id, "items": len(items), "missingExplain": missing, "unknownIds": unknown,
            "unassigned": unassigned, "fixed": sorted(fixes), "problems": problems,
            "doubts": [it["id"] for it in items if (it["explanation"] or {}).get("answerCheck") == "doubt"]}


def pack(amgi: Path, root: Path, set_id: str) -> dict:
    """해설 작성자에게 줄 한 세트: 교정을 얹은 문항·그림 경로·강의 필기 경로·이미 쓴 해설."""
    problems: list[str] = []
    s, items, _ = _fixed_items(amgi, root, set_id, problems, False)
    explain = load_explain([(root / "explain", "studyez")], set_id)
    lecture_map = {l["id"]: l for l in read_json(amgi / "data" / "lecture-map.json")["lectures"]}
    notes = []
    for n in s["lectures"]:
        lm = (lecture_map.get(f"L{n:02d}") if isinstance(n, int) else None) or {}
        bundle = lm.get("bundle") or lm.get("prevBundle")
        if bundle and (amgi / bundle).exists():
            notes.append(str(amgi / bundle))
    fig_dirs = [amgi / "webapp" / "public" / "pastexam-figures", root / "fixes" / "figures"]

    def fig_path(name: str) -> str:
        for d in fig_dirs:
            if (d / name).exists():
                return str(d / name)
        return name

    keep = ("id", "year", "number", "sharedPrompt", "stem", "choices", "answers", "answerMode", "answerStatus",
            "answerNote", "answerText", "repeatYears", "correctionNote", "originalAnswers")
    return {
        "setId": s["id"], "title": s.get("title"), "lectures": s["lectures"], "notes": notes,
        "items": [{**{k: it.get(k) for k in keep},
                   "figures": [fig_path(f["file"]) for f in it.get("figures", [])],
                   "existingExplanation": explain.get(it["id"])} for it in items],
        "problems": problems,
    }


def upload(root: Path, base: str, token: str, audience: str, only: list[str] | None = None,
           edition: str = EDITION) -> dict:
    """빌드 산출물을 서버에 올린다. 그림 먼저(크기가 같으면 건너뜀), 그다음 강의 문서.

    서버가 jokbo-solve/1 계약과 그림 존재를 다시 검사한다. `audience=admin`이면 관리자에게만 보인다.
    """
    import urllib.parse
    import urllib.request

    from runner.transport import Client

    out = root / edition
    index = read_json(out / "index.json")
    client = Client(base, token)
    lectures = [l for l in index["lectures"] if not only or l["eventId"] in only or l["number"] in only]
    names = sorted({f["file"] for l in lectures for it in read_json(out / l["file"])["items"]
                    for f in it.get("figures", [])})
    sent = skipped = 0
    for name in names:
        path = out / "figures" / name
        q = urllib.parse.quote(name)
        if client.call("GET", f"/api/admin/jokbo/figures/{q}").get("size") == path.stat().st_size:
            skipped += 1
            continue
        req = urllib.request.Request(f"{client.base}/api/admin/jokbo/figures/{q}", data=path.read_bytes(), method="PUT",
                                     headers={"Authorization": f"Bearer {token}", "Content-Type": "application/octet-stream"})
        client._open(req)
        sent += 1
    done = []
    for l in lectures:
        doc = read_json(out / l["file"])
        r = client.call("PUT", f"/api/admin/jokbo/events/{urllib.parse.quote(l['eventId'])}?audience={audience}", doc)
        done.append({"number": l["number"], "items": r["items"], "audience": r["audience"]})
    return {"figuresSent": sent, "figuresSkipped": skipped, "lectures": done}


def runner_token(cli: str | None) -> str:
    import os
    token = (cli or os.getenv("STUDYEZ_RUNNER_TOKEN", "")).strip()
    env = REPO / "server" / ".env"
    if not token and env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.startswith("RUNNER_TOKEN="):
                token = line.split("=", 1)[1].strip().strip('"')
    return token


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m runner.jokbo_solve")
    p.add_argument("command", choices=["build", "status", "pack", "check", "upload"])
    p.add_argument("set_id", nargs="?")
    p.add_argument("--amgi", type=Path, default=AMGI)
    p.add_argument("--subject", default=None,
                   help="쓸기가 만든 판(auto)의 과목. 주면 --edition 대신 그 과목의 auto 판을 쓴다")
    p.add_argument("--edition", choices=sorted(EDITIONS), default=EDITION,
                   help="2026-1: 감염과 면역 1차(amgi) · 2026-2: 2차(jokbo-solve/source-2) · "
                        "repro-1: 생식·성장·발달 1(생식성장발달 1/jokbo-solve/source) · "
                        "research-1: 의학연구 1(의학연구 1/jokbo-solve/source)")
    p.add_argument("--root", type=Path, default=None)
    p.add_argument("--timetable", type=Path, default=TIMETABLE)
    p.add_argument("--notes", type=Path, default=None, help="올해 필기 폴더(파일명으로 교수 확인). 기본: 판의 과목")
    p.add_argument("--api", default=None, help="API 주소(기본: STUDYEZ_API_BASE_URL 또는 운영)")
    p.add_argument("--token", default=None)
    p.add_argument("--audience", choices=["admin", "all"], default="admin",
                   help="admin: 관리자에게만(기본) · all: 학생에게도")
    p.add_argument("--only", nargs="*", help="올릴 강의 번호(18, 'CBL 1') 또는 eventId")
    a = p.parse_args(argv)
    if a.subject:
        try:
            a.edition = register_auto(a.subject)
        except ValueError as error:
            p.error(str(error))
    root = a.root or default_root(edition_subject(a.edition))
    amgi = edition_source(root, a.edition, a.amgi)
    if a.command == "build":
        r = build(amgi, root, a.timetable, a.notes or edition_notes(a.edition), a.edition)
        print(json.dumps({"out": str(root / a.edition), "totals": r["totals"], "lectures": len(r["lectures"]),
                          "unattached": r["unattachedSets"], "problems": r["problems"]}, ensure_ascii=False, indent=1))
    elif a.command == "upload":
        import os
        from runner.transport import DEFAULT_API_BASE
        token = runner_token(a.token)
        if not token:
            p.error("러너 토큰이 없다: --token, STUDYEZ_RUNNER_TOKEN, 또는 server/.env의 RUNNER_TOKEN")
        base = (a.api or os.getenv("STUDYEZ_API_BASE_URL") or DEFAULT_API_BASE).rstrip("/")
        print(json.dumps(upload(root, base, token, a.audience, a.only, a.edition), ensure_ascii=False, indent=1))
    elif a.command == "status":
        print(json.dumps(status(amgi, root), ensure_ascii=False, indent=1))
    else:
        if not a.set_id:
            p.error(f"{a.command} 에는 setId가 필요하다")
        fn = pack(amgi, root, a.set_id) if a.command == "pack" else check(amgi, root, a.set_id)
        print(json.dumps(fn, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
