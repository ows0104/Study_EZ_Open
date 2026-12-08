# 캘린더 정리 — 배포 준비

## 코드 리뷰·검증 결과
- `npm --prefix web run typecheck`·`build` 통과.
- 가짜 API 고정물(web/tests/redesign-shell.html, professor-preview.html)로 확인: 머리 카드 없음, 「오늘」이 다른 주에서 이번 주로 돌아오고 이번 주에서는 꺼짐,
  패널 번호·「수업」 줄 없음·순서 유지, 새 교수 「New」 연한 빨강 글씨(바탕 없음).
- `tests/professor-preview.test.cjs`의 기대값을 'New'로 고쳤다. 이 검사는 Playwright가 로컬에 없어 돌리지 못했다(CI에도 없음).
- `scripts/map_numbers.py --check`는 로컬 Python 환경의 수집 오류로 확인 못 함 — CI에 맡김.

## 배포 대상 버전·순서·데이터 변경
웹만(Pages). 서버·DB 변경 없음. master 병합이 검사 → 배포를 자동으로 돈다.

## 배포 후 확인·롤백
캘린더 머리 오른쪽에 「오늘」만 있는지, 패널 번호가 없는지, 새 교수 칸에 「New」가 연한 빨강으로 나오는지 본다. 롤백은 git revert.
