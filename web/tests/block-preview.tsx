// 「이번 블럭 예습 링크 만들기」 실제 컴포넌트를 가짜 API·가짜 확장으로 띄운다. 서버·AI 서비스를 부르지 않는다.
import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { BlockPreviewBatch } from "../src/calendar/BlockPreviewBatch";
import type { CalendarEntry } from "../src/calendar/entries";
import type { DisplayInfo } from "../src/calendar/kinds";
import { EXTENSION_SOURCE, MESSAGES, READY_ATTRIBUTE, WEBAPP_SOURCE } from "../src/bridge/protocol";
import { bumpPreviewVersion } from "../src/bridge/previewBridge";
import "../src/styles/base.css";
import "../src/styles/calendar.css";

document.documentElement.setAttribute(READY_ATTRIBUTE, "1.3.24");
const sent: string[] = [];
// 다시 만들기: 261208_03은 옛 링크가 있고, 보낸 뒤 링크가 저장되면 새 주소가 된다.
const saved = new Set<string>();
const oldLinks: Record<string, string> = { "261208_02": "https://chatgpt.com/share/x", "261208_03": "https://chatgpt.com/share/old-work" };

window.fetch = async (input, init) => {
  const url = String(input);
  const json = (body: unknown) => new Response(JSON.stringify(body), { headers: { "Content-Type": "application/json" } });
  if (url.endsWith("/api/admin/preview-prompt")) return json({ prompt: "" });
  if (url.endsWith("/preview-open")) return json({});
  if (url.includes("/files/")) return json({ url: "/local/notes.pdf" });
  const match = url.match(/\/api\/lectures\/([^/]+)\/([^/?]+)$/);
  if (match && !init?.method) {
    const runId = decodeURIComponent(match[2]);
    return json({ subject: decodeURIComponent(match[1]), runId, uid: runId, date: "2026-12-08", slot: 1, slotEnd: 1,
      startTime: "09:00", title: `강의 ${runId}`, professors: [], author: "", version: 1, course: "", files: [
        { id: `${runId}-n`, kind: "notes_prev", label: "", filename: "notes.pdf", sizeBytes: 1 },
        { id: `${runId}-j`, kind: "jokbo", label: "", filename: "jokbo.pdf", sizeBytes: 1 },
      ], preview: saved.has(runId) ? { provider: "chatgpt", shareUrl: `https://chatgpt.com/share/new-${runId}` }
        : oldLinks[runId] ? { provider: "chatgpt", shareUrl: oldLinks[runId] } : null,
      myPreview: null, prequiz: null, mainquiz: null });
  }
  throw new Error(`Unexpected preview API ${url}`);
};

const lecture = (runId: string, title: string, marks: Partial<CalendarEntry["lectures"][number]["marks"]> = {}) => ({
  subject: "감염", runId, title, professors: [], prequizProgress: null, grabbed: { pre: false, main: false },
  marks: { notesPrev: true, preview: false, prequiz: false, notesCurrent: false, quiz: false, ...marks },
});
const entry = (id: string, date: string, time: string, lectures: CalendarEntry["lectures"]): CalendarEntry => ({
  id, title: id, date, startTime: time, endTime: "", detail: "", professor: "", category: "lecture", course: "", lectures, jokboRounds: 0,
});

function Preview() {
  const [linked, setLinked] = useState<string[]>([]);
  useEffect(() => {
    function handle(event: MessageEvent) {
      const data = event.data;
      if (data?.source !== WEBAPP_SOURCE || data?.type !== MESSAGES.openPreview) return;
      sent.push(data.payload.lectureId);
      document.getElementById("sent")!.textContent = `확장이 받은 요청: ${sent.join(", ")} · 첨부 ${data.payload.files.length}개 · 자동전송 ${data.payload.autoSend} · ${data.payload.mode}`;
      window.postMessage({ source: EXTENSION_SOURCE, type: MESSAGES.openPreviewResult, requestId: data.payload.requestId, ok: true }, location.origin);
      // 몇 초 뒤 링크가 저장되어 시간표가 다시 읽힌 것처럼.
      window.setTimeout(() => {
        const runId = data.payload.lectureId.split("/")[1];
        saved.add(runId);
        setLinked((old) => [...old, runId]);
        bumpPreviewVersion();
      }, 4000);
    }
    window.addEventListener("message", handle);
    return () => window.removeEventListener("message", handle);
  }, []);
  const mark = (runId: string, extra = {}) => ({ preview: linked.includes(runId), ...extra });
  const entries = [
    entry("a", "2026-12-03", "09:00", [lecture("261203_01", "지난 강의 — 빠져야 함")]),
    entry("b", "2026-12-08", "09:00", [lecture("261208_01", "세균의 구조와 병원성", mark("261208_01"))]),
    entry("c", "2026-12-08", "10:00", [lecture("261208_02", "그새 링크가 생긴 강의", mark("261208_02"))]),
    entry("d", "2026-12-08", "13:00", [lecture("261208_03", "Work로 만든 링크 — 다시 만들기", { preview: true })]),
    entry("g", "2026-12-08", "15:00", [lecture("261208_04", "링크 있고 작년 필기 없음", { preview: true, notesPrev: false })]),
    entry("e", "2026-12-09", "09:00", [lecture("261209_01", "작년 필기 없는 강의", { notesPrev: false })]),
    entry("f", "2026-12-09", "10:00", [lecture("261209_02", "바이러스 복제 주기", mark("261209_02"))]),
  ];
  const info = new Map<string, DisplayInfo>(entries.map((e, i) => [e.id, { kind: "lecture", code: String(i + 1), block: "감염과 면역" }]));
  return <>
    <BlockPreviewBatch block="감염과 면역" entries={entries} info={info} todayKey="2026-12-05" onClose={() => {}} />
    <p id="sent" role="status" style={{ fontSize: 13 }}>확장이 받은 요청: 없음</p>
  </>;
}

createRoot(document.getElementById("root")!).render(<Preview />);
