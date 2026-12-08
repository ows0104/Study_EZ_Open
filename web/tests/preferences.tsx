/**
 * 스위치 값의 계정별 저장(docs/changes/2026-12-08-account-switches). 서버 없이 가짜 `/api/me/preferences`로
 * `src/preferences.ts`와 `<Toggle>`만 그린다.
 * 사본으로 먼저 그림 → 서버 값이 이김 → 서버에 없는 이 브라우저 값은 올림 → 누르면 그 키만 보냄 → 못 보낸 키는 다음에 같이 보냄.
 */
import { createRoot } from "react-dom/client";
import { flushSync } from "react-dom";
import "../src/styles/base.css";
import { Toggle } from "../src/Toggle";
import { useFlagPreference } from "../src/preferences";

const results: string[] = [];
const out = () => { document.getElementById("results")!.textContent = results.join("\n"); };
const check = (value: unknown, message: string) => { if (!value) throw new Error(message); results.push(`PASS ${message}`); out(); };
const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);
const wait = async (until: () => boolean, what: string) => {
  for (let i = 0; i < 100 && !until(); i++) await new Promise(r => setTimeout(r, 20));
  if (!until()) throw new Error(`timed out: ${what}`);
};

// 이 브라우저에 남아 있던 값(계정 저장 전에 누른 것)과 서버에 있는 값.
localStorage.clear();
localStorage.setItem("studyez:quiz-timer", "off");
localStorage.setItem("studyez-list-detail", "1");
const stored: Record<string, string> = { "studyez:mix-unseen": "1", "studyez-list-detail": "0" };
const patches: Record<string, string | null>[] = [];
let down = false, release: () => void = () => {};
const gate = new Promise<void>(resolve => { release = resolve; });
window.fetch = async (input, init) => {
  const url = String(input);
  if (!url.endsWith("/api/me/preferences")) return new Response("{}", { status: 404 });
  if (init?.method === "PATCH") {
    if (down) throw new TypeError("offline");
    const values = (JSON.parse(String(init.body)) as { values: Record<string, string | null> }).values;
    patches.push(values);
    for (const [key, value] of Object.entries(values)) { if (value === null) delete stored[key]; else stored[key] = value; }
  } else await gate;
  return new Response(JSON.stringify({ values: stored }), { status: 200, headers: { "Content-Type": "application/json" } });
};

function Switches() {
  const [timer, setTimer] = useFlagPreference("studyez:quiz-timer", true, "on", "off");
  const [detail, setDetail] = useFlagPreference("studyez-list-detail");
  const [unseen, setUnseen] = useFlagPreference("studyez:mix-unseen");
  const [fresh, setFresh] = useFlagPreference("studyez:test-fresh", true);
  return <p style={{ display: "flex", gap: 18 }}>
    <Toggle checked={timer} onChange={setTimer}>타이머</Toggle>
    <Toggle checked={detail} onChange={setDetail}>자세히</Toggle>
    <Toggle checked={unseen} onChange={setUnseen}>미열람 문항 보기</Toggle>
    <Toggle checked={fresh} onChange={setFresh}>새 스위치</Toggle>
    <Toggle checked={false} disabled onChange={() => {}}>잠김</Toggle>
  </p>;
}

const sw = (name: string) => [...document.querySelectorAll<HTMLButtonElement>('button[role="switch"]')].find(b => b.textContent === name)!;
const on = (name: string) => sw(name).getAttribute("aria-checked") === "true";

(async () => {
  try {
    flushSync(() => createRoot(document.getElementById("root")!).render(<Switches />));
    check(!on("타이머") && on("자세히") && !on("미열람 문항 보기") && on("새 스위치"), "before the server answers: this browser's copy, else the default");
    check(sw("잠김").disabled && sw("타이머").classList.contains("toggle"), "every switch is the one toggle");

    release();
    await wait(() => on("미열람 문항 보기"), "server value shown");
    check(!on("자세히"), "the server value wins over this browser's copy");
    check(localStorage.getItem("studyez-list-detail") === "0" && localStorage.getItem("studyez:mix-unseen") === "1", "the copy follows the server");
    await wait(() => patches.length === 1, "adopted value sent");
    check(same(patches[0], { "studyez:quiz-timer": "off" }) && !on("타이머"), "a value only this browser had is uploaded, not lost");
    check(!("studyez:test-fresh" in stored), "an untouched switch stores nothing (it follows the default)");

    flushSync(() => sw("미열람 문항 보기").click());
    check(!on("미열람 문항 보기"), "a click shows at once");
    await wait(() => patches.length === 2, "click sent");
    check(same(patches[1], { "studyez:mix-unseen": "0" }), "only the pressed key is sent");

    down = true;
    flushSync(() => sw("새 스위치").click());
    await new Promise(r => setTimeout(r, 60));
    check(!on("새 스위치") && patches.length === 2, "offline: the screen still follows the click");
    check(same(JSON.parse(localStorage.getItem("studyez:prefs-dirty")!), ["studyez:test-fresh"]), "the unsent key is remembered");
    down = false;
    flushSync(() => sw("타이머").click());
    await wait(() => patches.length === 3, "retry sent");
    check(same(patches[2], { "studyez:test-fresh": "0", "studyez:quiz-timer": "on" }), "the next save carries the unsent key too");
    check(localStorage.getItem("studyez:prefs-dirty") === null, "nothing left unsent");
    check(same(stored, { "studyez:mix-unseen": "0", "studyez-list-detail": "0", "studyez:quiz-timer": "on", "studyez:test-fresh": "0" }), "the account holds every pressed value");
    results.push("ALL PASSED"); out();
  } catch (error) { results.push(`FAIL ${String(error)}`); out(); }
})();
