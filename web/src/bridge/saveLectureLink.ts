import { api } from "../api";
import { previewProviders, type PreviewProvider } from "../types/lectures";
import type { LinkKind } from "./protocol";
import { bumpPreviewVersion } from "./previewBridge";

/**
 * 확장이 만들어 준 대화 링크를 그 자리에 저장한다. 종류에 따라 주인이 다르다.
 *
 *   chatgpt(`/c/`)            → 내 개인 예습 링크(`my-preview`)
 *   chatgpt_review            → 내 개인 복습 링크(`my-review`)
 *   chatgpt_share(`/share/`)  → 반 공통 기본 링크. **관리자만** 성공한다
 *
 * 확장은 링크를 **대화를 만든 그 탭**에만 밀어 준다(bridge/background.js `deliverPending`).
 * 그래서 강의 패널을 여는 화면은 모두 `usePreviewLink(saveLectureLink)`를 걸어야 한다 —
 * 강의 목록(`/study`)에는 이것이 없어서, 거기서 만든 복습 대화 링크가 저장되지 않고
 * 확장의 대기 목록에만 남았다(2026-12-08-study-list-review-link).
 *
 * 저장이 끝나면 열린 강의 패널이 강의 상세를 다시 부르도록 알린다.
 */
export async function saveLectureLink({ lectureId, kind, url }: { lectureId: string; kind: LinkKind; url: string }) {
  const [subject, runId] = lectureId.split("/");
  if (!subject || !runId) return;
  const shared = kind.endsWith("_share");
  const review = kind.endsWith("_review");
  const provider = (shared ? kind.slice(0, -6) : review ? kind.slice(0, -7) : kind) as PreviewProvider;
  if (!previewProviders.includes(provider)) return;
  const path = `${encodeURIComponent(subject)}/${encodeURIComponent(runId)}`;
  await api(shared ? `/api/admin/lectures/${path}/preview` : `/api/lectures/${path}/${review ? "my-review" : "my-preview"}`, {
    method: "PUT",
    body: JSON.stringify(shared ? { provider, shareUrl: url } : { provider, conversationUrl: url }),
  });
  bumpPreviewVersion();
}
