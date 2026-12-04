# 모아풀기 강의별 중요도·저장값 기본 — 배포 준비

## 코드 리뷰·검증 결과

- server: `root_mix`(root_mix·root_mix_v4 2개)·`route_contract` 통과. 새 검사: 고른 적 없는 강의 `focus` null,
  `PUT …/focus` 뒤 그 값(TIERS 순서), 두 번째 선택이 마지막 값.
- web(슬라이더판): `web-types` 통과. `root-batch` 브라우저 검사 4/4 통과 — 첫 검사의 칩 조작을 슬라이더로(강의 하나 Essential만 → 0문항·
  「강의마다 다름」, 전체 Core 선분 → 모든 강의 Core~Optional, 손잡이 겹치지 않음, 재개는 Core만 구간으로)와 새 검사(두 번째 강의에
  Essential만 저장 → 그 줄만 Essential, 첫 강의는 전부, 화면에서 바꿔도 저장값 그대로).
  오늘 학습 슬라이더 고정물 `root-today-prereqs.html` 19개 통과(부품 분리 회귀).
  브라우저 창: 저장값 Essential~Core 강의가 그 구간으로 시작, 실제 마우스 끌기로 끝 손잡이 이동·「강의마다 다름」 사라짐, 375px 폭 가로 넘침 없음.
  스크린숏 `runs/_development/2026-11-27-mix-lane-focus/batch-start-saved-focus.png`.

## 배포 대상 버전·순서·데이터 변경

- master 병합 = API(Cloud Run)·웹(Pages) 자동 배포. 서버·웹 순서 제약 없음(옛 서버면 처음 값이 전부일 뿐).
- 데이터 변경 없음.

## 배포 후 확인·롤백·필요한 사람 승인

- 확인: 라이브 `/mix` 응답에 `focus`, 강의 화면에서 범위를 좁힌 강의를 모아풀기에 넣어 그 줄의 슬라이더가 저장값 구간인지.
- 롤백: `git revert` 후 병합(자동 배포). 데이터 변경이 없어 되돌릴 기록은 없다.
- 승인: master 병합(배포)은 사용자 확인 뒤. 칩판 병합 승인(「Yes, merge」)은 「잠만 저게 아니라 슬라이드로.」로 거둬졌고,
  슬라이더판에 다시 「Yes, merge」를 받았다.

## 배포 결과(2026-11-28)

- PR #272 https://github.com/ows0104/Study_EZ_Open/pull/272 — Ready 뒤 CI(Tests and build) 통과(헤드 23924042), 병합 커밋 ecf67d0e.
- master 「Test and deploy」 run 46140281124 성공(Tests and build·Deploy production API).
- 라이브 API `/api/health` revision ecf67d0e72b8… 확인.
- Pages: 라이브 index 번들이 부르는 `RootBatch-*.js` 청크에 `mq-mix-lane-range`·`mq-mix-differs`가 있음 확인.
- 하지 않은 것: 로그인한 운영 화면에서 저장값 구간으로 시작하는지 직접 보지 않았다(배포 전 합성 고정물로만 확인).
