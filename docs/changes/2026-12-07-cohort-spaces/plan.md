# 학번별 공간 분리(다른 학년 확장) — 구현 계획

## 변경 범위·대상 파일·순서

PR 넷으로 나눈다. 앞의 것이 병합·배포돼야 뒤의 것이 뜻이 있다. 각 PR은 Draft로 열고 로컬 검사 뒤 Ready로 바꾼다.
넷째 뒤에야 둘째 학번을 실제로 연다 — 그 전까지 학번은 하나뿐이라 사용자에게 보이는 변화는 없다.

### PR 1 — 열과 격리(학번은 아직 하나)

1. `server/app/models/accounts.py`: 새 `Cohort`, `Profile.cohort`, `AppGrant.cohort`, `Notice.cohort`. `models/lectures.py`: `TimetableEvent.cohort`·`Lecture.cohort`·`CourseAlias` 키.
2. `server/app/cli.py`: `ensure_columns`에 새 열(기본값 = 첫 학번), `course_alias` 키 바꾸기, 첫 학번 줄과 한 번뿐인 계정 채우기, `seed-timetable --cohort`(새 학번은 칸 id에 `<학번>-`를 붙이고, 파일에 없는 칸 지우기가 그 학번 안에서만 돈다).
3. 새 `server/app/cohorts.py`: 세션에 학번을 싣고(`enter`) 그 세션의 ORM 문장에 조건을 붙인다(`do_orm_execute` + `with_loader_criteria`). 경로 검사(`guard_path`), 겹침(`taken_elsewhere`), 저장소를 바로 읽는 자리용 `lecture_shown`·`events_shown`.
4. `server/app/auth.py`: `CurrentUser.cohort`, 문 셋(`require_app`·`require_admin`·`require_runner`)이 학번을 싣고 경로를 검사한다. 환경 변수 러너 토큰 = 첫 학번.
5. 조회 자리는 고치지 않는다. 조건이 못 닿는 네 곳만 고친다: `routes/admin.py`(강의 올리기 409·새 강의에 학번·별칭 키·승인 때 학번), `routes/jokbo.py`(족보 요약·끝나지 않은 판), `routes/study_visibility.py`(숨긴 키), `routes/me.py`(`/me`에 학번).
6. `server/tests/test_cohort_isolation.py`: 격리 쓸기(읽기 77개 × 둘째 학번 세 사람, 반대 방향, 쓰기 77개 404, 대조), 주인 없는 줄, 겹침 409, 시간표 넣기.

처음 계획은 직접 조회 46줄(파일 23개)을 공용 함수로 옮기는 것이었다. 세어 보니 강의 키를 가진 표가 34개이고 그 표를 읽는 자리가 훨씬 많아, 한 곳을 빠뜨리면 새는 구조였다. 세션에서 거르는 쪽으로 바꿨다.

실측(2026-12-07, 로컬 SQLite): 조건 마흔 개를 문장마다 다 붙이면 요청당 +20 ms였다. 문장에 든 표의 조건만 붙이게 해 +1~3 ms다(시간표 19.7 → 21.4 ms, 오늘 학습 15.3 → 18.7 ms, 관리 개요 14.7 → 15.2 ms).

### PR 2 — 러너를 학번에 묶기

PR 1 위에 쌓는다(브랜치 `claude/cohort-runner`).

1. `server/app/auth.py` `require_runner`: 토큰 해시(`cohort.runner_token_hash`, 유일) → 학번. 환경 변수 토큰 = 첫 학번. 러너 학번 밖의 강의 거절과 새 강의에 학번 찍기는 PR 1의 문이 이미 한다.
2. `server/app/cli.py`: `cohort-list`·`cohort-add`·`cohort-token`·`cohort-auto`. `init-db`는 토큰 해시의 유일 색인이 없으면 붙인다(`ensure_cohort_token_index`) — PR 1의 코드로 표가 먼저 섰어도 순서와 무관하게 유일해진다.
3. `server/app/jobs/queue.py`: `runner_name(db)` — 박동이 학번마다 한 줄. 쓰는 곳 다섯(`prequiz_jobs.py`·`jobs/views.py`·`admin.py`·`lectures.py`). 일감 집기·`MAX_RUNNING`·자동 하루 상한은 세션 격리로 이미 학번별이라 고치지 않았다(검사로 확인).
4. `server/app/routes/admin.py` `_auto_main_job`: `cohort.auto_main_quiz`가 꺼진 학번은 자동 요청을 안 넣는다.
5. `server/app/routes/jokbo.py`: 족보 그림 키를 학번마다(첫 학번은 그대로).
6. `studyez_contracts/cohorts.py`: 첫 학번의 키를 서버와 러너가 같이 쓴다.
7. `runner/profile.py`와 진입점(`cli/main.py`), `agent.py`(자기 자료 폴더로 블럭 읽기 — 전에는 `watch.DEFAULT_ROOT` 고정), `blocks.py`·`ahead.py`(sqlite 시간표의 학번 필터, 식별표는 첫 학번만), `filenames.py`, `desktop.py`(창 제목·도우미에 runs 알리기·러너 띄우기), `scripts/runner_desktop_jobs.py`, `scripts/install-runner-desktop.ps1 -Runs -Name`.
8. 검사: `server/tests/test_cohort_isolation.py`의 러너 부분을 진짜 학번 토큰으로 바꾸고 `runners`를 더했다. `tests/runner/test_profile.py`. `server/tests/test_cohort_cli.py`(색인 덧붙이기·학번 명령).

처음 계획의 `--profile <파일>` 인자는 두지 않았다. 러너가 띄우는 자식 명령이 전부 `--runs`를 받으므로 프로필을 runs 폴더에 두면 넘길 것이 없다.

### PR 3 — 사람과 관리 화면

PR 2 위에 쌓는다(브랜치 `claude/cohort-people`).

1. `server/app/auth.py`: `CurrentUser.operates`·`manages`, 문 `require_platform_admin`·`require_platform_runner`. 학번 토큰 러너는 `is_admin`이 아니라 `operates`로 들어온다.
2. 문을 지나는 경로 전부를 갈랐다(지금 `require_admin` 48곳·`require_platform_admin` 12곳·`require_runner` 26곳·`require_platform_runner` 3곳). 강의·일감·출제·승인·사용 현황·공지는 `require_admin` 그대로(운영자에게 열린다 — 강의 쪽은 세션이 학번으로 거른다).
   플랫폼 전용으로 옮긴 것: `routes/site_prompts.py`의 고치기(읽기는 운영자도 — 공용 대화를 만들 때 읽는다), `routes/feedback.py`, `routes/spotter/*`.
   경로 안에서 `user.is_admin`을 직접 보던 열한 파일은 `user.manages`로 바꿨다. `is_admin`을 남긴 자리는 플랫폼 관리자를 뜻하는 곳이다(땡시, `/me`, 사람·공지·학번의 범위 판정).
3. 새 `server/app/routes/cohorts.py`(본인 학번 고르기·관리 화면의 학번 경로). 학번 규칙은 `server/app/cohorts.py`의 `listed`·`register`·`rename`·`issue_runner_token`·`set_auto_main_quiz`로 옮겨 cli와 같이 쓴다.
4. `routes/admin.py`(사용자 목록·승인을 `cohorts.people`·`person`으로, 운영자 지정), `routes/usage.py`(같은 필터), `routes/notices.py`(쓴 사람의 학번·`everyCohort`), `routes/me.py`(`canManage`·`multiCohort`).
5. 웹: `types/account.ts`, `settings/CohortPicker.tsx`(설정·승인 대기), `admin/CohortsTab.tsx`·`AdminPage.tsx`·`UsersTab.tsx`, `notices/NoticesPage.tsx`, `shell/Sidebar.tsx`,
   `calendar/PreviewAction.tsx`(공용 프롬프트 고치기는 플랫폼만). `me.isAdmin`으로 관리 도구를 그리던 화면 파일은 전부 `me.canManage`로 바꿨다.
6. 검사: 새 `server/tests/test_cohort_people.py`(진짜 로그인 경로로 — 고르기·플랫폼 관리자·운영자·공지·옮기기·학번 관리),
   `test_route_contract.py`에 경로 여덟, `test_cohort_isolation.py`의 승인 기대(다른 학번 사람은 404), `web/tests`의 `/api/me` 가짜에 `canManage`, 새 고정물 `web/tests/cohorts.html`.

처음 계획의 「바꾸기 전에 알린다」는 결정 6으로 바뀌었다(묻는 창 없음, 한 줄 안내). 「승인을 다시 받는지」는 결정 5(승인된 채로)다.

### PR 4 — 문서와 로컬 시범 (만든 대로)

1. 새 `docs/cohorts.md`: 학번 여는 순서(등록 → 토큰 → 러너 프로필 → 시간표 → 운영자 → 첫 강의 → 자동 Main-Quiz), 열린 뒤 확인, 닫기, 로컬에서 먼저 열어 보기, 아직 첫 학번 모양인 것.
2. `README.md` 「현재 흐름」(예전 이름 「한 장 그림」)과 읽을 문서 표, `docs/architecture.md`의 「학번」 절, `docs/map.md` 두 줄, `docs/commands.md`의 학번 명령, `runner/CLAUDE.md`·`server/CLAUDE.md`에 한 줄씩.
3. 이용방법 화면(`GuidePage.tsx`): 학번이 둘 이상일 때만 「학번」 한 줄과 관리자 단락 하나.
4. 둘째 학번을 격리된 로컬 sqlite·디스크 저장소에서 끝까지 열었다 — 기록은 `trial.md`. 운영에는 쓰지 않았다.
5. 시범이 드러낸 셋을 고쳤다: 로컬 시험 계정이 학번을 오갈 수 있게(`auth.py`·`routes/cohorts.py`, 검사 `tests/test_cohort_local.py`), 러너 「마지막 응답」 시각에 시간대, `cohort-list`의 첫 학번 토큰 표시.

## 검사 명령과 성공 조건

- 서버: `server/.venv/Scripts/python.exe -m tests <필터>`를 `PYTHONPATH=..`로(worktree의 계약을 보게), 격리된 로컬 DB·저장소에서. 새 격리 쓸기 검사가 통과하고 경로 인자를 못 채운 경로가 0이어야 한다.
- 러너: `python -m pytest tests/runner`.
- 웹: typecheck·build·`web/tests`.
- 개명·옮기기가 많으므로 `ruff --select F821`로 진입점이 깨지지 않았는지 따로 본다.
- 성공 조건은 intent의 넷이다. 특히 「첫 학번 사용자는 전후가 같다」는 PR 1 배포 뒤 운영에서 읽기 전용으로 확인한다(시간표·오늘·학습률 응답을 배포 전후로 비교).
- 병합 뒤에는 병합 커밋에서 한 번 더 재현한다.

## 위험·복원·승인할 범위

위험:

- **조건이 안 붙는 자리가 격리를 뚫는다**(`text()` SQL, 저장소를 바로 읽는 경로, 프로세스 안 캐시). 그래서 손으로 세지 않고 경로 전부를 도는 검사를 PR 1의 수용 기준으로 둔다.
- **첫 학번의 회귀.** 「자기 강의인 것만」으로 거르면 강의 줄 없이 남은 옛 기록과 강의 키가 빈 계정 설정이 사라진다(기존 검사가 잡았다). 첫 학번은 「다른 학번 것만 뺀다」로 걸러 학번이 하나뿐인 동안 아무 줄도 안 빠지게 했다.
  요청마다 드는 시간은 위 실측대로 +1~3 ms다. 운영(Postgres)에서는 배포 뒤 읽기 전용으로 다시 본다.
- **스스로 학번을 옮길 수 있다.** 학번 사이의 벽은 승인된 사람끼리는 넘을 수 있는 벽이 된다. 실수로 섞이는 것은 막지만 일부러 옮겨 보는 것은 막지 않는다(2026-12-07 결정).
- **대시보드의 열린 작업과 겹침.** `routes/root_learning.py`·`state.py`·`lecture_mastery.py`·`models/lectures.py`·`models/jobs.py`를 건드리는 행이 여럿 있다. 대부분 오래된 행으로 보이나, Build를 시작할 때 브랜치가 살아 있는지 하나씩 확인하고 대시보드 행을 구현 범위로 다시 쓴다.
- **한 노트북.** 출제량이 학번 수만큼 는다. Codex 주간 한도, 디스크(재생 사본·runs), 노트북이 자면 두 학번이 같이 멈춘다. 코드로 푸는 일이 아니라 운영 결정이다.
- **새 학번의 시간표·족보 모양.** 정규화 규칙이 첫 학번 시간표에 맞춰져 있다. 시범에서 드러나는 것은 새 작업으로 연다.

복원: 서버·웹은 이전 revision으로 되돌린다. 더한 열·표는 남겨도 옛 코드가 읽지 않는다. `course_alias` 키 변경은 되돌리는 문장을 release.md에 적어 둔다.

따로 승인받을 것(실행 직전에 구체적 범위로 묻는다):

1. 운영 DB 스키마 변경(PR 1의 열·표·키).
2. 둘째 학번을 운영에 여는 일: 학번 등록, 러너 토큰 발급, 시간표 넣기, 운영자 지정 — 계정 권한과 새 공개 범위다.
3. 새 학번의 자동 Main-Quiz 요청을 켜는 일(강의 자료가 외부 모델로 나가고 학생에게 공개된다).

PR 1을 병합하기 전에 정해져야 하는 것은 intent의 미정 1(지금 학년의 학번 글자·화면 이름)이다. 미정 2(작년 필기)는 시범 전까지면 된다.
