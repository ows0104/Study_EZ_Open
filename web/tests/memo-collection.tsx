/**
 * 자유 노트의 「메모 모음」(docs/changes/2026-12-10-memo-collection). 가짜 API로 NotesPage만 띄운다.
 * 지금은 화면 확인용(프로토타입) — `?memos`로 열면 「메모 모음」이 열린 채 뜬다.
 */
import { createRoot } from "react-dom/client";
import { MemoryRouter } from "react-router-dom";
import "../src/styles/base.css";

const results: string[] = [];
const show = () => { document.getElementById("results")!.textContent = results.join("\n"); };

const COLLECTION = {
  updatedAt: "2026-12-10T00:12:00Z",
  lectures: [
    { key: "감염과 면역/261105_05", title: "세균 독소와 병원성", date: "2026-11-05",
      quiz: [
        { id: "q1", question: "콜레라 독소가 장 상피세포에서 cAMP를 올리는 기전은?", at: "2026-12-08T10:00:00Z",
          text: "**Gs** 고정 → cAMP↑. 백일해는 `Gi` 억제라 결과는 같고 표적이 다르다." },
        { id: "q2", question: "내독소(LPS)를 만드는 세균은?", at: "2026-12-09T09:30:00Z",
          text: "그람음성만.\n- lipid A가 독성\n- O 항원은 혈청형" },
      ],
      jokbo: [
        { id: "j1", question: "2025 가교수 12번 · 다음 중 A-B 독소가 아닌 것은?", at: "2026-12-09T11:10:00Z", text: "선지 3이 헷갈림. superantigen은 A-B 구조가 아니다." },
      ] },
    { key: "감염과 면역/261107_02", title: "바이러스의 복제", date: "2026-11-07",
      quiz: [
        { id: "q3", question: "역전사효소를 쓰는 DNA 바이러스는?", at: "2026-12-09T20:05:00Z",
          text: "| 바이러스 | 유전체 |\n|---|---|\n| HBV | 부분 이중가닥 DNA |\n| HIV | (+)ssRNA |\n\n> HBV만 DNA인데 RT를 쓴다" },
      ],
      jokbo: [] },
    { key: "감염과 면역/261110_03", title: "항생제 내성 기전", date: "2026-11-10",
      quiz: [],
      jokbo: [
        { id: "j2", question: "2024 나교수 7번 · MRSA의 내성 기전은?", at: "2026-12-07T08:00:00Z", text: "mecA → PBP2a" },
        { id: "j3", question: "2023 나교수 3번 · ESBL 생성균의 치료제는?", at: "2026-12-10T00:12:00Z", text: "carbapenem. 3세대 cephalosporin은 **안 됨**." },
      ] },
  ],
};
const NOTES = [
  { id: "n1", title: "감염과 면역 정리", tags: ["감염"], updatedAt: "2026-12-09T12:00:00Z",
    blocks: [{ id: "b1", type: "h1", html: "세균" }, { id: "b2", type: "text", html: "그람 염색부터 다시 보기" }] },
  { id: "n2", title: "시험 전날 볼 것", tags: [], updatedAt: "2026-12-06T03:00:00Z", blocks: [{ id: "b3", type: "todo", html: "독소 표", checked: false }] },
];

window.fetch = (async (input: RequestInfo | URL) => {
  const path = decodeURIComponent(new URL(String(input), location.origin).pathname);
  const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
  if (path === "/api/me") return json({ id: "test", email: "student@studyez.kr", approved: true, isAdmin: false, canManage: false, cohort: "2026", multiCohort: false });
  if (path === "/api/me/memo-collection") return json(location.search.includes("empty") ? { updatedAt: "", lectures: [] } : COLLECTION);
  if (path === "/api/me/notes") return json({ notes: NOTES.map(({ blocks: _blocks, ...summary }) => summary) });
  const note = NOTES.find(n => path === `/api/me/notes/${n.id}`);
  if (note) return json(note);
  return json({});
}) as typeof fetch;

try {
  const { NotesPage } = await import("../src/notes/NotesPage");
  createRoot(document.getElementById("root")!).render(<MemoryRouter><NotesPage /></MemoryRouter>);
  if (location.search.includes("memos")) {
    for (let i = 0; i < 100 && !document.querySelector(".notes-item.is-memos"); i++) await new Promise(resolve => setTimeout(resolve, 50));
    document.querySelector<HTMLButtonElement>(".notes-item.is-memos .notes-item-open")?.click();
  }
  results.push("view"); show();
} catch (cause) {
  results.push(`FAIL ${(cause as Error).message}`); show();
  console.error(cause);
}
