# 브라우저 탭 제목이 앞 화면 것으로 남는 문제 (2026-12-10)

## Intent

사용자(12-10, 캘린더 화면의 탭이 「족보 모아풀기 · Study_EZ」·「오답노트 · Study_EZ」로 보이는 화면 2장):
「탭 이름을 보면, 왔다갔다하는 과정에서 진짜 아무 탭 이름이나 붙는 거 같아. 이 현상이 왜 발생하는 건지 검토하고 해결해줘.」

## 원인

탭 제목을 화면마다 `document.title`에 직접 썼다.

- 제목을 쓰는 화면은 12곳뿐이었다. 캘린더·자유 노트·공지사항·이용방법·관리·족보 풀이는 쓰지 않아서,
  그리로 가면 **직전 화면의 제목이 그대로 남았다**(족보 모아풀기 → 캘린더, 오답노트 → 캘린더).
- 강의 목록·오늘·설정은 떠날 때 「들어올 때의 제목」으로 되돌렸다. 들어올 때의 제목이 이미 남은 제목이면 그것을 다시 살렸다.
- 나머지는 떠날 때 아무것도 하지 않았다.

## 변경

- 새 `web/src/pageTitle.ts`: 탭 제목을 쓰는 유일한 곳.
  - 주소로 이름이 정해지는 화면은 표(`SCREENS`)에서 찾는다. 좌측 메뉴 화면은 메뉴 이름(`MENU_LABEL`)을 그대로 쓴다:
    오늘·캘린더·강의 목록·오답노트·자유 노트·공지사항, 그리고 이용방법·관리·개인정보처리방침·족보·복습 퀴즈·전체 문항·전체 문제.
  - 받아 온 뒤에야 아는 이름(강의명, 모아풀기 종류)과 위에 뜨는 설정 창은 `usePageTitle(name)`으로 그 위에 얹는다.
    얹은 화면이 사라지면 아래 이름으로 돌아간다(설정을 닫으면 아래 화면의 강의명).
  - 형식은 모두 `이름 · Study_EZ`. 이름이 없는 화면(연결 학습, 강의명을 받기 전)과 로그인·승인 대기는 `Study_EZ`.
- `web/src/App.tsx`: 앱 셸이 보이는 화면의 주소로 제목을 맞춘다(`useScreenTitle`).
- 화면의 `document.title` 줄을 지우거나 `usePageTitle`로 바꿨다:
  `bank/BankBatch·BankStudy·BankCatalog·RootBatch·RootLearning·RootQuestionList`, `jokbo/JokboMix·WrongNotePage`,
  `lecture/LecturePage·QuizPage`, `settings/SettingsPage`, `today/TodayPage`.

바뀌는 표시: 예습 퀴즈·기존 복습 화면(`QuizPage`)의 제목 끝에 다른 화면처럼 ` · Study_EZ`가 붙는다
(「예습 퀴즈 · 강의명」 → 「예습 퀴즈 · 강의명 · Study_EZ」). 서버·DB 변경 없음.

## Test

- `npm --prefix web run typecheck`, `npm --prefix web run build`.
- `node --test web/tests/page-title.test.cjs`: 화면 이름표, 제목이 남지 않음, 받아 온 이름, 설정 창을 닫은 뒤, 로그인 전,
  그리고 `src` 안에서 `document.title`을 쓰는 곳이 `pageTitle.ts` 하나뿐인지.
- 고정물 `web/tests/page-title.html?path=/study/jokbo-mix`(실제 App + 가짜 API)에서 좌측 메뉴로 오가며 `document.title` 확인:
  족보 모아풀기 → 캘린더 → 오답노트 → 캘린더 → 자유 노트 → 공지사항 → 이용방법 → 오늘 → 강의 목록 → 캘린더 모두 화면 이름,
  설정 열기 「설정」 → 닫기 「캘린더」, 강의 화면 「강의명」 → 설정 → 닫기 「강의명」 → 캘린더 → 뒤로 「강의명」 → 앞으로 「캘린더」.
