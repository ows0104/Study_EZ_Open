import { useBankLink } from "../bank/bankBridge";
import { usePreviewLink } from "./previewBridge";
import { saveLectureLink } from "./saveLectureLink";

/**
 * 확장이 보내는 대화 링크·문제은행 답을 받아 저장하는 **단 한 곳**. 로그인한 앱 셸(App.tsx)에 한 번 붙는다.
 *
 * 확장은 링크를 **대화를 만든 Study EZ 탭에만** 보낸다(bridge/background.js `deliverPending`).
 * 예전에는 캘린더·강의 상세·Main-Quiz 학습 화면이 각자 받았고, 같은 강의 패널을 여는 강의 목록에는 받는 곳이 없어
 * 거기서 만든 대화 링크가 저장되지 않았다(2026-12-08-study-list-review-link). 저장할 곳과 내용은 어느 화면에서
 * 만들었든 같으므로 화면마다 두지 않는다(2026-12-08-one-link-receiver).
 *
 * 저장이 끝나면 `bumpPreviewVersion()`이 울리고, 열린 화면은 `usePreviewVersion()`으로 다시 읽는다.
 * 화면에 다시 `usePreviewLink`·`useBankLink`를 걸면 같은 링크를 두 번 저장한다(`tests/bridge/test_lecture_link_save.cjs`가 막는다).
 */
export function LinkReceiver() {
  useBankLink();
  usePreviewLink(saveLectureLink);
  return null;
}
