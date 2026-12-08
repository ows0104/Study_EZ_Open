# 확장 링크 받기를 앱 전체 한 곳으로 (2026-12-08)

## 사용자 요청

> useBankLink도 강의 목록에 붙여줘.
> 근데 캘린더랑 강의목록이랑 똑같은 링크, 똑같은 정보를 하는거 아니야? 접근 방식만 다른 거 아니야? 굳이 나눠야해?

## 판단

나눌 이유가 없다. 캘린더·강의 목록·강의 상세는 같은 강의 패널을 열고, 저장하는 곳(`my-review`·`my-preview`·
관리자 공유 링크·문제은행 답)과 내용도 같다. 다른 것은 화면에 들어오는 길뿐이다.
그런데 확장이 보낸 링크를 받는 코드(`usePreviewLink`·`useBankLink`)는 화면마다 따로 붙어 있었다.
그래서 붙이지 않은 화면에서 저장이 빠졌다. 강의 목록이 그랬다(#380에서 그 화면에만 붙였다).
이번에 받는 곳을 하나로 합친다.

확장은 링크를 **대화를 만든 탭에만** 보낸다. 그 탭이 어느 화면에 있든 로그인한 앱 셸은 늘 떠 있으니, 셸에서 받으면 빠지는 화면이 없다.

## 바꾼 것

- 새 `web/src/bridge/LinkReceiver.tsx`: `useBankLink()`와 `usePreviewLink(saveLectureLink)`를 부르는 빈 컴포넌트.
- `web/src/App.tsx`: 승인된 사용자의 셸에 `<LinkReceiver />`를 하나 붙였다. 화면 전환·설정 겹층과 상관없이 떠 있다.
- 받기 사본을 지운 곳: `calendar/CalendarPage.tsx`, `lecture/LecturePage.tsx`, `bank/StudyOverview.tsx`(#380), `bank/RootLearning.tsx`.
- 캘린더는 저장 뒤 시간표를 다시 불러 칸의 점을 갱신했다. 이제는 `usePreviewVersion()`이 바뀔 때 다시 부른다.
  강의 상세와 열린 강의 패널은 원래 그 값을 보고 다시 읽는다.
- 이제 「오늘」·노트·예습 퀴즈 같은 다른 화면에 있던 탭에서도 링크가 저장된다.

## 검사

- `tests/bridge/test_lecture_link_save.cjs`: 저장 자리 세 갈래·거르는 경우, `web/src` 안에서 `usePreviewLink(`·`useBankLink(`를 부르는 곳이
  `bridge/LinkReceiver.tsx` 하나뿐인지, `App.tsx`가 그것을 붙이는지. 화면에 다시 붙이면 같은 링크를 두 번 저장하므로 이 검사가 막는다.
- `node --test tests/bridge/*.cjs web/tests/wait-for-api.test.mjs web/tests/bank-bridge.test.cjs`: 140개 통과.
- `tsc -b --noEmit`: 이번 변경에서는 오류가 없다. `RootPdfSlides.tsx`의 `pdfjs-dist` 오류는 로컬 `node_modules`가 옛것이라서 나고,
  웹 빌드는 CI에서 확인한다.
- 첫 번들에는 더 실리는 것이 없다. `bankBridge`는 원래 캘린더가 첫 번들에서 불러오던 것이다.
- 실제 확장으로 하는 확인은 배포 뒤 사용자 화면에서 한다. 서버·DB·확장·프롬프트 변경은 없다.
