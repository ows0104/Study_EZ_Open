# 강의 목록에서 만든 복습 대화 링크가 저장되지 않음 (2026-12-08)

## 사용자 요청

> 강의 목록 페이지에서 복습대화 만들기를 했을때, 링크 저장이 되어야하는데 계속 안돼.

## 원인

개인 대화 링크는 이렇게 저장된다.

1. 강의 패널의 「＋ 만들기」가 확장에 대화를 열어 달라고 한다(`requestPreview`).
2. AI 탭에서 대화가 생기면 확장이 그 링크를 **대화를 만든 Study EZ 탭에만** 보낸다
   (`bridge/background.js`의 `deliverPending`, 대기 열쇠에 탭 번호가 들어간다).
3. 그 탭의 화면이 `usePreviewLink`로 링크를 받아 `PUT my-review`/`my-preview`로 저장하고, 확장에 「저장했다」를 돌려준다.

3번을 하는 화면이 캘린더(`CalendarPage.tsx`)와 강의 상세(`LecturePage.tsx`)뿐이었다.
강의 목록(`/study`, `bank/StudyOverview.tsx`)도 같은 강의 패널(`EventPanel`)을 열지만 받는 곳이 없어서,
거기서 만든 대화의 링크는 아무도 받지 않았다. 링크는 확장의 대기 목록에만 남았고, 그 탭을 닫으면 사라졌다.
예습 개인 대화도 같은 이유로 강의 목록에서는 저장되지 않았다.

## 바꾼 것

- 새 `web/src/bridge/saveLectureLink.ts`: 확장이 준 링크를 종류대로 저장하고(개인 예습 `my-preview`, 개인 복습 `my-review`,
  공유 `admin …/preview`), 열린 강의 패널이 다시 읽도록 `bumpPreviewVersion()`을 부른다. 캘린더·강의 상세의 저장과 같은 규칙이다.
- `web/src/bank/StudyOverview.tsx`: `usePreviewLink(saveLectureLink)` 한 줄.
- 캘린더·강의 상세의 저장 코드는 그대로 뒀다. 다른 세션이 `CalendarPage.tsx`를 고치는 중이라, 이 함수로 합치는 것은 그 뒤에 한다.

## 검사

- 새 `tests/bridge/test_lecture_link_save.cjs`: 저장 자리 세 갈래, 잘못된 식별자·모르는 제공자는 저장 안 함,
  강의 패널을 여는 세 화면에 모두 `usePreviewLink`가 걸려 있는지.
- `node --test tests/bridge/*.cjs web/tests/wait-for-api.test.mjs` 135개 통과. `npm --prefix web run build`는 CI에서 확인.
- 실제 확장으로 하는 확인은 배포 뒤 사용자 화면에서 한다(로컬 브라우저 창에는 확장이 없다).
- 서버·DB·확장·프롬프트 변경 없음.
