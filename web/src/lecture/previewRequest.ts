import { api } from "../api";
import { absoluteUrl, type PreviewFile } from "../bridge/previewBridge";
import type { LectureDetail } from "../types/lectures";

/** 강의 상세·자료 API의 앞부분. */
export function lectureBase(subject: string, runId: string) {
  return `/api/lectures/${encodeURIComponent(subject)}/${encodeURIComponent(runId)}`;
}

/**
 * 예습 대화에 붙일 자료: 작년 필기 + 이 강의에 연결된 족보.
 *
 * 서명 URL은 수명이 짧아 보내기 직전에 받는다. 강의 패널의 한 편 만들기와
 * 블럭 일괄 만들기가 같은 자료를 붙이도록 한 자리에 둔다. 작년 필기가 없으면 빈 목록이다.
 */
export async function previewFiles(base: string, detail: LectureDetail): Promise<PreviewFile[]> {
  const notesPrev = detail.files.find((file) => file.kind === "notes_prev");
  if (!notesPrev) return [];
  const sources = [notesPrev, ...detail.files.filter((file) => file.kind === "jokbo")];
  return Promise.all(sources.map(async (file) => {
    const { url } = await api<{ url: string }>(`${base}/files/${file.id}?purpose=preview_attach`);
    return { id: file.id, filename: file.filename, downloadUrl: absoluteUrl(url), contentType: file.contentType };
  }));
}
