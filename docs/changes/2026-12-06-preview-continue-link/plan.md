# 구현 계획

## 대상 파일·순서
1. `web/src/calendar/EventPanel.tsx`: 예습 대화 줄의 읽기 대상 바꾸기, 「공통 대화 ↗」 글자 링크.
2. `web/src/calendar/PreviewAction.tsx`: 개인 대화 만들기·onRemake·예습 개인 프롬프트 편집 제거, 빈 칸 문구. 쓰지 않게 된 import 정리.
3. `web/src/notices/GuidePage.tsx`: 예습 개인 대화 설명.
4. `docs/development/usage-actions.md`: create는 2026-12-06부터 새로 안 쌓인다는 한 줄.

## 검사
- `npm --prefix web run typecheck`, `npm --prefix web run build`, 관련 웹 고정물 검사, PR CI.
- 로컬 미리보기로 내 대화 있음/없음 두 경우의 패널 확인. 운영 DB 미사용.

## 위험·복원·승인
- 웹만, 복원은 PR revert. master 병합(=운영 자동 배포)은 사용자 확인 후.
