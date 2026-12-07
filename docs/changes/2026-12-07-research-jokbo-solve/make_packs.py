# -*- coding: utf-8 -*-
"""의학연구 1 해설 작성 입력(packs/<setId>.json)을 만든다 (2026-12-07).

    python docs/changes/2026-12-07-research-jokbo-solve/make_packs.py

생식·성장·발달 1 때의 make_packs.py를 그대로 쓰고 판·책·필기 찾기만 바꾼다.
올해(2026) 필기는 블럭 첫날이라 아직 없다 — 2025 → 2023 → 2022 순으로 준다.
"""
from __future__ import annotations

import importlib.util
import sys
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent

# 강의 제목 → 필기 파일명에서 찾을 말(공백 뺀 글자). 해마다 제목이 조금씩 달라 손으로 적는다.
NOTE_KEYS = {
    "서론: 연구방법론 총론": ["연구방법론총론"],
    "인과성 평가와 연구의 타당도": ["인과성"],
    "연구설계-1: 사례군연구, 단면연구, 생태학적연구": ["사례군"],
    "연구설계-2: 환자대조군 연구": ["환자대조군", "환자대조군연구"],
    "연구설계-3: 코호트연구": ["코호트"],
    "연구설계-4: 실험역학연구 및 무작위배정임상시험": ["실험역학"],
    "연구설계-5: 신뢰도/타당도 및 바이어스": ["바이어스"],
    "조사도구(설문지) 작성 및 입력": ["조사도구"],
    "연구계획서 작성법 및 학생 주도 연구 실습 소개": ["연구계획서"],
    "연구윤리 강의": ["윤리"],
    "통계강의-1: T검정과 분산분석(모수/비모수 분석)": ["T검정"],
    "통계강의-2: 상관분석 및 선형회귀분석": ["상관분석", "상관회귀"],
    "통계강의-3: 카이제곱 및 피셔정확성검정, McNemar": ["카이제곱"],
    "통계강의-4: 로짓회귀분석 및 반복측정 자료분석": ["로짓", "로지스틱", "반복측정"],
    "통계강의-5: 생존분석": ["생존분석"],
    "통계강의-6: 연구대상수 산출": ["대상수", "대상 수"],
}


def main() -> int:
    spec = importlib.util.spec_from_file_location(
        "repro_make_packs", HERE.parent / "2026-12-01-repro-jokbo-solve" / "make_packs.py")
    base = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(base)
    js = base.js
    base.EDITION = "research-1"
    base.ROOT = js.default_root(js.edition_subject(base.EDITION))
    base.SRC = base.ROOT / "source"
    notes_dir = Path.home() / "SynologyDrive" / "의학연구 1" / "필기"
    book_dir = Path.home() / "SynologyDrive" / "의학연구 1" / "족보"
    base.BOOKS = {"2026판": str(book_dir / "2026" / "의학연구1 족보.pdf"),
                  "2020판": str(book_dir / "2020" / "2020 의학연구1.pdf")}

    def note_files(title: str, years=("2026", "2025", "2023", "2022")) -> list[str]:
        keys = ["".join(k.split()) for k in NOTE_KEYS.get(title, [])]
        out = []
        for y in years:
            d = notes_dir / y
            if not d.is_dir():
                continue
            for f in sorted(d.iterdir()):
                name = "".join(unicodedata.normalize("NFC", f.name).split())
                if f.suffix.lower() == ".pdf" and any(k in name for k in keys):
                    out.append(str(f))
        return out

    base.note_files = note_files
    return base.main()


if __name__ == "__main__":
    sys.exit(main())
