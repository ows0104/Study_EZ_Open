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
 * 받는 곳은 앱 셸의 `LinkReceiver` 하나다. 화면마다 따로 받지 않는다(2026-12-08-one-link-receiver).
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
