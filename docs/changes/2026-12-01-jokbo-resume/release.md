# 족보 이어풀기·그림 만료 자동 갱신 — 배포 준비

## 코드 리뷰·검증 결과

- web: typecheck·build 통과, `node --test tests/jokbo-resume.test.cjs tests/jokbo-selection.test.cjs` 11/11.
  `tests/bank-links.test.cjs`는 이 변경과 무관하게 master에서 이미 실패(BankPanel의 `./MainQuizWatch` 의존, 5d779779) — 이번 검사에서 뺐다.
- 로컬 격리 고정물(scratchpad 래퍼 → `server/tests/serve_jokbo_mix_fixture.py`, 임시 sqlite·저장소, 운영 무관)과 실제 앱(BrowserRouter)으로 확인:
  - 모아풀기 4/9 답 화면에서 새로고침 → 같은 문항·같은 고른 답·답 화면으로 복원. 복원된 답에서 Z는 답 취소 안 함.
  - 다른 조합(Lecture B만) 시작 화면에 「이어풀기 4 / 9」. 새 판 시작 후 답 없이 뒤로 → 이전 판 그대로. 「이어풀기」 → 원래 3강의 주소·4/9로.
  - 끝까지 → 「9문항」 끝 화면, 저장 지움, 세 칸 `POST …/rounds`.
  - 강의 목록: 선택 없이 「족보 이어풀기 2 / 8」만 있는 막대, 선택 시 기존 단추 옆. 900px 폭에서 줄바꿈, 375px 시작 화면 확인.
  - 강의 하나 족보: 3/6에서 새로고침 복원, 시작 화면 「이어풀기 3 / 6」.
  - 깨진 그림(404) → 족보 문서 다시 받기 1회, 반복 없음.
  - 오답노트: 깨진 그림(404) → `GET /api/jokbo/wrong-notes` 1회 더, 반복 없음, 정상 그림은 그대로.
- 남은 위험: 기기 간 이어풀기 없음. Playwright 회귀 검사는 이 PC에 없어 미실행.

## 배포 대상 버전·순서·데이터 변경

웹만(Pages). 서버·DB·족보 문서 변경 없음. master 병합 후 기존 자동 배포.

## 배포 후 확인·롤백·필요한 사람 승인

배포 후 족보 모아풀기 몇 문항 → 새로고침 → 같은 위치인지. 롤백은 git revert(되돌릴 수 있는 코드 배포, 사용자 작업 요청 「네, 진행해」로 진행).
