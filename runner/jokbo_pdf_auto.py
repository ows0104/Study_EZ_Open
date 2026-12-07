# -*- coding: utf-8 -*-
"""쓸기가 족보 첨부 PDF를 스스로 만든다 (2026-12-07, docs/changes/2026-12-07-block-start-auto).

Main-Quiz 앞 단계는 PDF만 읽는다. 족보가 `.md` 조각으로 올라간 편은 첫 필기 업로드의 자동 요청이 조용히 건너뛰어졌고
(2026-11-30 생식성장발달 1, 2026-12-07 의학연구 1), 그때마다 사람이 PDF를 만들어야 했다. 이제 쓸기가 편의 조각이
정해지는 자리에서 `runner.jokbo_pdf`로 PDF를 만들고 `runner.jokbo_pdf_verify`로 원본과 대조한다.

- 같은 조각으로 만든 PDF가 이미 있고 해시가 맞으면 아무것도 하지 않는다.
- 파일·쪽 머리가 어긋난 실패(`is_hard`)면 PDF를 달지 않고 `.md`로 둔다. manifest의 `failed`에 조각과 이유를 적어
  같은 조각으로는 다시 만들지 않는다(족보를 다시 자르면 조각 경로가 바뀌어 다시 시도한다).
- 그 밖의 검증 표시(절단본이 문항을 잘못 가른 자리 — 넘침·잘림·글로 옮긴 문항)는 막지 않는다. PDF를 달고 `flags`에 적는다.
- PDF 도구(PyMuPDF)가 없는 실행 환경(러너 창의 server venv)과 원본 족보가 없는 PC에서는 조용히 `.md`로 둔다.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path

FOLDER = "jokbo-pdf"
LOCK = ".building"
LOCK_STALE_SECONDS = 900


def _manifest(folder: Path) -> dict:
    try:
        return json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _same(a, b) -> bool:
    try:
        return Path(a).resolve() == Path(b).resolve()
    except (OSError, TypeError, ValueError):
        return False


def ready(folder: Path, run_id: str, slice_md: Path) -> Path | None:
    """같은 조각에서 만든, 해시가 맞는 PDF. 없으면 None."""
    try:
        row = _manifest(folder)["runs"][run_id]
        pdf = folder / row["file"]
        if _same(row["slice"], slice_md) and pdf.is_file() and hashlib.sha256(pdf.read_bytes()).hexdigest() == row["sha256"]:
            return pdf
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def notes(runs_dir: Path, subject: str, run_id: str) -> list[str]:
    """사람이 볼 것: 이 편의 PDF를 못 만든 이유, 또는 만든 PDF의 검증 표시."""
    m = _manifest(Path(runs_dir) / "_materials" / subject / FOLDER)
    failed = (m.get("failed") or {}).get(run_id)
    if failed:
        return [f"족보 PDF를 못 만들었다(.md로 둔다 — Main-Quiz 자동 요청이 서지 않는다): {'; '.join(failed.get('why', []))[:200]}"]
    flags = ((m.get("runs") or {}).get(run_id) or {}).get("flags") or []
    return [f"족보 PDF 검증 표시 {len(flags)}건(올렸다, 눈으로 볼 것): {'; '.join(flags)[:200]}"] if flags else []


def ensure(runs_dir: Path, subject: str, run_id: str, slice_md: Path) -> Path | None:
    """이 편의 족보 PDF. 없으면 만든다. 만들 수 없으면 None(부르는 쪽이 .md를 쓴다). 예외를 내지 않는다."""
    runs_dir, slice_md = Path(runs_dir), Path(slice_md)
    folder = runs_dir / "_materials" / subject / FOLDER
    pdf = ready(folder, run_id, slice_md)
    if pdf is not None:
        return pdf
    failed = (_manifest(folder).get("failed") or {}).get(run_id)
    if failed and _same(failed.get("slice"), slice_md):
        return None
    cut = slice_md.parent.parent.parent if slice_md.parent.parent.name == "교수별" else slice_md.parent
    if not slice_md.with_suffix(".json").is_file() or not (cut / "cut.json").is_file():
        return None
    try:
        from runner import jokbo_pdf, jokbo_pdf_verify     # PyMuPDF가 없으면 여기서 접는다
    except ImportError:
        return None
    lock = folder / LOCK
    try:
        folder.mkdir(parents=True, exist_ok=True)
        if lock.exists() and time.time() - lock.stat().st_mtime > LOCK_STALE_SECONDS:
            lock.unlink()
        os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
    except OSError:
        return None                                        # 다른 쓸기가 만드는 중이다 — 이번 회차는 .md
    try:
        why: list[str] = []
        try:
            jokbo_pdf.configure(cut, runs=runs_dir)
            if not all(Path(p).is_file() for p in jokbo_pdf.BOOKS.values()):
                return None                                # 원본 족보 PDF가 이 PC에 없다 — 실패로 적지 않는다
            jokbo_pdf.build_runs([run_id], slices={run_id: slice_md})
            found, _ = jokbo_pdf_verify.verify([run_id])
            messages = found.get(run_id, [])
            why = [m for m in messages if jokbo_pdf_verify.is_hard(m)]
            flags = [m for m in messages if not jokbo_pdf_verify.is_hard(m)]
        except Exception as error:                         # 조각·원본이 예상 밖 모양 — 쓸기를 멈추지 않는다
            why, flags = [f"{type(error).__name__}: {error}"], []
        manifest = _manifest(folder)
        if why:
            row = (manifest.get("runs") or {}).pop(run_id, None)
            if row:
                (folder / row.get("file", "")).unlink(missing_ok=True)
            manifest.setdefault("failed", {})[run_id] = {"slice": str(slice_md), "why": why}
        else:
            manifest.setdefault("runs", {}).setdefault(run_id, {})["flags"] = flags
            (manifest.get("failed") or {}).pop(run_id, None)
        (folder / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
        return None if why else ready(folder, run_id, slice_md)
    finally:
        try:
            lock.unlink()
        except OSError:
            pass
