"""풀이용 족보 문항의 사이트 교정(2026-12-10, docs/changes/2026-12-10-jokbo-site-fix).

관리자가 사이트에서 문항의 발문·선지·답·해설을 고친 것. 족보 문서(R2)는 그대로 두고,
서버가 문서를 내려줄 때 문항마다 이 교정을 얹는다 — 러너가 족보를 다시 올려도 교정이 남는다.

교정(`patch`)에는 **바꾼 칸만** 든다. 얹은 결과는 jokbo-solve/1 문항 계약을 다시 지나야 하고,
답을 바꿨으면 원래 답안지 답(`originalAnswers`)과 사유(`correctionNote`)가 문항에 함께 남는다.

표준 라이브러리만 쓴다. DB·서버·모델 호출에 의존하지 않는다.
"""

from __future__ import annotations

import copy
from typing import Any

from .solve import JokboSolveError, answer_status, validate_item

ITEM_KEYS = ("stem", "sharedPrompt", "choices", "answers", "answerMode", "allCorrect")
EXPLAIN_KEYS = ("text", "choiceNotes", "caution")


def _current(item: dict[str, Any], key: str) -> Any:
    if key == "allCorrect":
        return bool(item.get("allCorrect"))
    if key == "sharedPrompt":
        return item.get("sharedPrompt") or ""
    return item.get(key)


def _current_explain(item: dict[str, Any], key: str) -> Any:
    x = item.get("explanation") or {}
    if key == "choiceNotes":
        return list(x.get("choiceNotes") or [])
    return x.get(key) or ""


def site_patch(base: dict[str, Any], wanted: dict[str, Any]) -> dict[str, Any]:
    """폼이 보낸 값(`wanted`) 가운데 원래 문항(`base`)과 다른 칸만 남긴다. 모르는 칸은 버린다."""
    patch: dict[str, Any] = {}
    for key in ITEM_KEYS:
        if key in wanted and wanted[key] is not None and wanted[key] != _current(base, key):
            patch[key] = wanted[key]
    explain = wanted.get("explanation") or {}
    changed = {key: explain[key] for key in EXPLAIN_KEYS
               if key in explain and explain[key] is not None and explain[key] != _current_explain(base, key)}
    if changed:
        patch["explanation"] = changed
    return patch


def apply_site_fix(base: dict[str, Any], patch: dict[str, Any], note: str, evidence: str) -> dict[str, Any]:
    """교정을 얹은 새 문항. `base`는 바꾸지 않는다. 계약에 안 맞으면 `JokboSolveError`."""
    where = f"교정 {base.get('id')}"
    if not isinstance(patch, dict) or not patch:
        raise JokboSolveError(f"{where}: 바뀐 것이 없다")
    if not isinstance(note, str) or not note.strip():
        raise JokboSolveError(f"{where}: 사유가 비어 있다")
    unknown = set(patch) - set(ITEM_KEYS) - {"explanation"}
    if unknown:
        raise JokboSolveError(f"{where}: 모르는 칸 {sorted(unknown)}")
    item = copy.deepcopy(base)
    before = list(item.get("answers") or [])
    was_all = bool(item.get("allCorrect"))

    if "stem" in patch:
        item["stem"] = patch["stem"]
    if "sharedPrompt" in patch:
        if patch["sharedPrompt"]:
            item["sharedPrompt"] = patch["sharedPrompt"]
        else:
            item.pop("sharedPrompt", None)
    if "choices" in patch:
        item["choices"] = list(patch["choices"])
        item.pop("choiceStyles", None)
    if "answerMode" in patch:
        item["answerMode"] = patch["answerMode"]
    if "allCorrect" in patch:
        item["allCorrect"] = bool(patch["allCorrect"])
    if "answers" in patch:
        item["answers"] = list(patch["answers"])
    if item.get("allCorrect"):
        item["answers"] = []
    answers, mode = item["answers"], item.get("answerMode")
    key_changed = answers != before or bool(item.get("allCorrect")) != was_all
    if key_changed:
        # 답안지 답이 처음 바뀐 때의 값을 남긴다(로컬 교정이 이미 바꿨으면 그쪽이 원래 답이다).
        item.setdefault("originalAnswers", before)
        if answers or item.get("allCorrect"):
            item.pop("answerText", None)
    item["selectCount"] = len(answers) if mode == "all_of" and answers else 1
    item["answerStatus"] = answer_status(answers, mode, bool(item.get("allCorrect")))

    change = patch.get("explanation")
    x = item.get("explanation")
    if change:
        if not isinstance(change, dict) or set(change) - set(EXPLAIN_KEYS):
            raise JokboSolveError(f"{where}: 해설 교정은 {', '.join(EXPLAIN_KEYS)}만")
        if x is None:
            x = {"basis": {"kind": "knowledge"}, "answerCheck": "agree", "source": "studyez"}
        if "text" in change:
            x["text"] = change["text"]
        if "choiceNotes" in change:
            x["choiceNotes"] = list(change["choiceNotes"])
        if "caution" in change:
            if change["caution"]:
                x["caution"] = change["caution"]
            else:
                x.pop("caution", None)
        item["explanation"] = x
    if x is not None:
        if item["answerStatus"] == "missing":
            x["answerCheck"] = "no-key"
        else:
            x.pop("proposedAnswers", None)
            if key_changed or x.get("answerCheck") == "no-key":
                x["answerCheck"] = "agree"      # 사람이 답을 정했다 — 「답안지 답 의심」은 풀렸다
        if not item["choices"] and not x.get("choiceNotes"):
            x.pop("choiceNotes", None)

    item["verification"] = "corrected"
    item["correctionNote"] = " ".join(t for t in [base.get("correctionNote"), note.strip()] if t)
    item["correctionEvidence"] = " · ".join(t for t in [base.get("correctionEvidence"), evidence] if t)
    item["siteFixed"] = True
    validate_item(item, where)
    return item
