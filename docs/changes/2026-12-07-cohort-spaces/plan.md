# 학번별 공간 분리(다른 학년 확장) — 구현 계획

## 변경 범위·대상 파일·순서

PR 넷으로 나눈다. 앞의 것이 병합·배포돼야 뒤의 것이 뜻이 있다. 각 PR은 Draft로 열고 로컬 검사 뒤 Ready로 바꾼다.
넷째 뒤에야 둘째 학번을 실제로 연다 — 그 전까지 학번은 하나뿐이라 사용자에게 보이는 변화는 없다.

### PR 1 — 열과 격리(학번은 아직 하나)

1. `server/app/models/accounts.py`: 새 `Cohort`, `Profile.cohort`. `models/lectures.py`: `TimetableEvent.cohort`·`Lecture.cohort`·`CourseAlias` 키. `Notice.cohort`.
2. `server/app/cli.py`: `ensure_columns`에 새 열(기본값 = 첫 학번), `course_alias` 키 바꾸기, `cohort` 첫 줄, `seed-timetable --cohort`(새 학번은 칸 id에 학번을 붙인다).
3. `server/app/auth.py`: `CurrentUser.cohort`, 강의 경로 학번 검사를 `require_app` 안에 둔다(경로에 `subject`·`run_id`가 있으면 본다 — 쓰는 곳 134곳을 고치지 않는다).
4. 새 `server/app/cohorts.py`: `lectures_of`·`events_of`·`cohort_of_generation`·`cohort_of_event`·겹침 거절.
5. 직접 조회 46줄(파일 23개)을 4의 함수로 옮긴다: `routes/timetable.py`·`study_plan.py`·`root_learning.py`·`root_generation.py`·`usage.py`·`admin.py`·`bundles.py`·`study_visibility.py`·`lecture_notes.py`·`connections.py`·`cards.py`·`quiz_publication.py`·`common.py`·`bank_api/*`·`jokbo.py`·`notices.py`·`jobs/queue.py`·`matching.py`.
6. `server/tests`: 격리 쓸기 검사(앱 경로 전부를 둘째 학번 계정으로), 겹침 409, 학번 빈 계정.
7. `routes/me.py`: `/me`에 학번·역할.

### PR 2 — 러너를 학번에 묶기

1. `server/app/auth.py` `require_runner`: 토큰 해시 → 학번. 환경 변수 토큰 = 첫 학번.
2. `routes/admin.py`(올리기)·`bank_api/publication.py`·`root_generation.py`·`jokbo.py`·`cards.py`·`quiz_publication.py`: 러너 학번 밖의 강의 거절, 새 강의에 학번 찍기.
3. `routes/prequiz_jobs.py`·`jobs/queue.py`: 학번별 집기·`MAX_RUNNING`·자동 하루 상한·`RunnerBeat` 이름. `_auto_main_job`은 `cohort.auto_main_quiz`를 본다.
4. `runner`: 프로필(`--profile <파일>`: root·runs·timetable·토큰 파일·CODEX_HOME·잠금 폴더), `agent.py:823`이 `--root`를 쓰게, `scripts/agent.ps1`·`install-runner-desktop.ps1`에 프로필 인자, 창 제목에 학번.
5. `tests/runner`·`server/tests`: 둘째 학번 토큰으로 첫 학번 강의에 쓰기·집기가 안 되는지, 프로필 없이 띄우면 명령이 지금과 같은지.

### PR 3 — 사람과 관리 화면

1. `server/app/auth.py`: 운영자 판정(`app_grant.role == admin` + 자기 학번). `routes/admin.py`: 사용자 목록·승인을 학번으로, 학번 등록·토큰 발급·운영자 지정(관리자만), 학번 바꾸기.
2. 관리자 전용으로 남길 것과 운영자에게 열 것을 경로마다 가른다(`require_admin` 쓰는 곳 전수).
3. `web/src/auth.tsx`·승인 대기 화면(학번 고르기)·머리의 학번 이름·`web/src/admin`(학번 관리, 목록 거르기).
4. `web/tests`·`server/tests`: 운영자가 다른 학번 사용자를 승인·조회 못 하는지.

### PR 4 — 문서와 시범 준비

1. `README.md` 「한 장 그림」, `docs/architecture.md`, `docs/map.md`, `runner/CLAUDE.md`, `server/CLAUDE.md`, 새 `docs/cohorts.md`(학번 열기 절차: 등록 → 토큰 → 프로필 → 시간표 → 운영자 → 첫 강의).
2. 둘째 학번을 로컬 격리 DB·저장소에서 끝까지 한 번 연다(시간표 넣기 → 러너 프로필로 강의 올리기 → 계정 승인 → 화면). 운영에는 쓰지 않는다.

## 검사 명령과 성공 조건

- 서버: `server/.venv/Scripts/python.exe -m tests <필터>`를 `PYTHONPATH=..`로(worktree의 계약을 보게), 격리된 로컬 DB·저장소에서. 새 격리 쓸기 검사가 통과하고 경로 인자를 못 채운 경로가 0이어야 한다.
- 러너: `python -m pytest tests/runner`.
- 웹: typecheck·build·`web/tests`.
- 개명·옮기기가 많으므로 `ruff --select F821`로 진입점이 깨지지 않았는지 따로 본다.
- 성공 조건은 intent의 넷이다. 특히 「첫 학번 사용자는 전후가 같다」는 PR 1 배포 뒤 운영에서 읽기 전용으로 확인한다(시간표·오늘·학습률 응답을 배포 전후로 비교).
- 병합 뒤에는 병합 커밋에서 한 번 더 재현한다.

## 위험·복원·승인할 범위

위험:

- **빠뜨린 조회 한 곳이 격리를 뚫는다.** 그래서 손으로 세지 않고 경로 전부를 도는 검사를 PR 1의 수용 기준으로 둔다.
- **첫 학번의 회귀.** 강의 경로 검사가 요청마다 강의 한 줄을 더 읽는다(같은 세션이라 뒤 조회는 다시 안 읽는다). 느려지는지 PR 1에서 잰다.
- **대시보드의 열린 작업과 겹침.** `routes/root_learning.py`·`state.py`·`lecture_mastery.py`·`models/lectures.py`·`models/jobs.py`를 건드리는 행이 여럿 있다. 대부분 오래된 행으로 보이나, Build를 시작할 때 브랜치가 살아 있는지 하나씩 확인하고 대시보드 행을 구현 범위로 다시 쓴다.
- **한 노트북.** 출제량이 학번 수만큼 는다. Codex 주간 한도, 디스크(재생 사본·runs), 노트북이 자면 두 학번이 같이 멈춘다. 코드로 푸는 일이 아니라 운영 결정이다.
- **새 학번의 시간표·족보 모양.** 정규화 규칙이 첫 학번 시간표에 맞춰져 있다. 시범에서 드러나는 것은 새 작업으로 연다.

복원: 서버·웹은 이전 revision으로 되돌린다. 더한 열·표는 남겨도 옛 코드가 읽지 않는다. `course_alias` 키 변경은 되돌리는 문장을 release.md에 적어 둔다.

따로 승인받을 것(실행 직전에 구체적 범위로 묻는다):

1. 운영 DB 스키마 변경(PR 1의 열·표·키).
2. 둘째 학번을 운영에 여는 일: 학번 등록, 러너 토큰 발급, 시간표 넣기, 운영자 지정 — 계정 권한과 새 공개 범위다.
3. 새 학번의 자동 Main-Quiz 요청을 켜는 일(강의 자료가 외부 모델로 나가고 학생에게 공개된다).

Build에 들어가기 전에 정해져야 하는 것은 intent의 미정 1(학번 표기)·4(학번 변경 규칙)다. 2·3·5는 PR 2·시범 전까지면 된다.
