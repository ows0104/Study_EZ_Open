# 설정: 플로팅 창·분류 탭, 색 조합 견본 복구, 회원 탈퇴 — 배포 준비

## 코드 리뷰·검증 결과

2026-12-08, `claude/settings-layout-fold`(base `origin/master` 5359bc05, 병합 전 최신 master를 합쳐 다시 검사).

| 검사 | 결과 |
|---|---|
| `npm run typecheck` | 통과 |
| `npm run build` | 통과 |
| `node --test tests/settings-menu.test.cjs tests/today.test.cjs tests/shortcuts.test.cjs` | 28개 통과 |
| `server: python -m tests withdrawal / preferences / shortcuts / cohort / study_management / smoke` | 전부 통과(임시 SQLite) |

화면 확인(가짜 응답, `web/tests/redesign-shell.html?path=/settings`, 캘린더 위): 창·분류 탭 네 개·초기화, 색 견본 다섯 개 색 보임
(견본 칸 높이 0 → 30px), 순서 탭에 사이드바·강의 패널, 일반 탭에 학번(학번 하나면 이름만), 계정 탭에 이메일·회원 탈퇴. 탭 전환·닫기 동작. 좌측 메뉴 설정 아이콘은 톱니바퀴.

## 배포 대상 버전·순서·데이터 변경

웹·서버 한 PR. 스키마 변경·운영 DB 준비 없음. 새 API `POST /api/me/withdraw`는 부른 사람 자신의 StudyEZ 기록만 익명 ID로 옮긴다.

## 배포 후 확인·롤백·필요한 사람 승인

배포 후 운영 화면에서 설정 창·색 견본 확인. 탈퇴는 운영에서 시험하지 않는다(되돌릴 수 없음) — 검사는 격리 DB로 했다.
롤백은 PR 되돌리기. 사용자 승인: 기능 범위·탈퇴 데이터 정책은 2026-12-08 대화의 질문 답(intent.md). 2026-12-08 사용자 「이대로 구현해서 병합 배포 진행해줘」(학번·톱니바퀴 아이콘 추가 요청과 함께).
