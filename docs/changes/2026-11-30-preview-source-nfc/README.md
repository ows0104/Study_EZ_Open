# 예습 원본 파일명을 NFC로 비교한다

## Intent

사용자 2026-11-30: 「이거 문제가 안 올라왔어」. 생식성장발달 1/261201_02(나이에 따른
생리적 변화, 12-01 수업)의 예습 덱 15문항은 11-29 22:38에 다 만들어졌는데 서버에는
`pre-items 0문항`이 남았다.

## 원인

`runner/publish.py` `_add_prev_year`가 예습 원본이 확인된 짝(2025 최정연)과 다르면
`pre_target.json`의 `prev_pdf` 파일명이 고른 원본(2023 김광일)과 같은지 다시 본다.
고른 원본 이름은 `preview_sources`가 NFC로 적고, Synology의
`2023/[231128_02] 나이에 따른 생리적 변화(김광일)_성시훈v1.pdf`는 디스크에서 NFD였다
(65자 대 40자). 같은 파일이 「예습 원본 변경」으로 읽혀 Pre-Quiz 전체가 보류됐다.

## 변경

- 그 비교의 파일명·과목명을 양쪽 다 NFC로 맞춘다. 정말 다른 원본이면 그대로 보류한다.
- `tests/runner/test_publish_hold.py`에 NFD 이름(통과)과 다른 원본(보류) 두 경우.

## 검사

- 새 테스트는 고치기 전 코드에서 실패, 고친 뒤 통과.
- `pytest tests/runner`: 945 통과, 1 실패
  (`test_shortcut_installer_supports_korean_filename_in_windows_powershell`, 고치기 전 master에서도 같은 실패).

## 운영 반영

- 2026-11-30 이 브랜치 worktree에서 `runner publish 생식성장발달 1 --run-id 261201_02`
  한 편만 올렸다: pre_apkg·슬라이드 15장·run-meta·pre-items 15문항. 서버 `preItemCount=15`,
  예습 링크는 그대로.
- 러너(.runtime 설치본)는 merge 후 새로 깔아야 이 고침을 쓴다. 그 전까지 같은 모양(NFD 파일명 +
  짝과 다른 원본)의 편은 계속 보류된다.
