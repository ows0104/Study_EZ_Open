"""풀이용 족보 문항의 사이트 교정(studyez_contracts/jokbo/fix.py): 바꾼 칸만 남기고, 얹은 결과가 문항 계약을 지난다."""
import copy

import pytest

from studyez_contracts.jokbo import JokboSolveError, apply_site_fix, site_patch, validate_item

EXPLAIN = {"text": "t", "choiceNotes": ["a", "b", "c"], "caution": "의심", "basis": {"kind": "notes", "pages": [3]},
           "answerCheck": "doubt"}


def _item(**extra):
    return {"id": "x", "year": 2022, "number": 14, "stem": "발문", "choices": ["가", "나", "다"], "answers": [3],
            "answerMode": "one_of", "selectCount": 1, "answerStatus": "key", "verification": "pending",
            "explanation": copy.deepcopy(EXPLAIN), **extra}


def test_patch_keeps_only_changes():
    base = _item()
    wanted = {"stem": "발문", "choices": ["가", "나", "다"], "answers": [2], "answerMode": "one_of", "allCorrect": False,
              "sharedPrompt": "", "explanation": {"text": "t", "choiceNotes": ["a", "b", "c"], "caution": ""}, "junk": 1}
    assert site_patch(base, wanted) == {"answers": [2], "explanation": {"caution": ""}}
    assert site_patch(base, {"stem": "발문"}) == {}


def test_answer_fix_keeps_original_and_settles_doubt():
    base = _item()
    snapshot = copy.deepcopy(base)
    got = apply_site_fix(base, {"answers": [2]}, " 답안지 오기 ", "사이트 교정 2026-12-10")
    assert base == snapshot                                   # 원문은 그대로
    assert got["answers"] == [2] and got["originalAnswers"] == [3] and got["verification"] == "corrected"
    assert got["correctionNote"] == "답안지 오기" and got["siteFixed"] is True
    assert got["explanation"]["answerCheck"] == "agree" and got["explanation"]["basis"] == EXPLAIN["basis"]
    validate_item(got)


def test_text_only_fix_keeps_doubt_and_key():
    got = apply_site_fix(_item(), {"stem": "고친 발문", "explanation": {"caution": ""}}, "오타", "e")
    assert got["stem"] == "고친 발문" and got["answers"] == [3] and "originalAnswers" not in got
    assert got["explanation"]["answerCheck"] == "doubt" and "caution" not in got["explanation"]


def test_local_correction_stays_the_original():
    base = _item(verification="corrected", correctionNote="로컬 교정", correctionEvidence="p.4", originalAnswers=[1])
    got = apply_site_fix(base, {"answers": [2]}, "다시", "사이트")
    assert got["originalAnswers"] == [1] and got["correctionNote"] == "로컬 교정 다시" and got["correctionEvidence"] == "p.4 · 사이트"


def test_all_correct_missing_and_new_explanation():
    got = apply_site_fix(_item(), {"allCorrect": True}, "전원 정답", "e")
    assert got["answerStatus"] == "all-correct" and got["answers"] == [] and got["originalAnswers"] == [3]
    got = apply_site_fix(_item(), {"answers": []}, "답 미상", "e")
    assert got["answerStatus"] == "missing" and got["explanation"]["answerCheck"] == "no-key"
    got = apply_site_fix(_item(answers=[1, 2], answerStatus="key-multiple"), {"answerMode": "all_of"}, "둘 다", "e")
    assert got["answerStatus"] == "key" and got["selectCount"] == 2
    got = apply_site_fix(_item(explanation=None), {"explanation": {"text": "새 해설", "choiceNotes": ["", "", ""]}}, "해설", "e")
    assert got["explanation"]["basis"] == {"kind": "knowledge"} and got["explanation"]["answerCheck"] == "agree"


@pytest.mark.parametrize("patch", [
    {},                                              # 바뀐 것 없음
    {"answers": [4]},                                # 선지 밖 답
    {"choices": ["가", "나"]},                        # 선지 수가 줄었는데 선지별 해설·답은 그대로
    {"stem": " "},                                   # 빈 발문
    {"explanation": {"choiceNotes": ["하나"]}},       # 선지 수와 다른 선지별 해설
    {"explanation": {"basis": {"kind": "notes"}}},   # 못 고치는 칸
    {"year": 2020},                                  # 모르는 칸
])
def test_rejects(patch):
    with pytest.raises(JokboSolveError):
        apply_site_fix(_item(), patch, "사유", "e")


def test_note_required():
    with pytest.raises(JokboSolveError):
        apply_site_fix(_item(), {"answers": [2]}, " ", "e")
