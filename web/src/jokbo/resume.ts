import type { JokboBand, JokboItem } from "../types/jokbo";
import type { Shown } from "./marks";
import type { Verdict } from "./selection";

/**
 * 족보 이어풀기(docs/changes/2026-12-01-jokbo-resume, 사용자 「하다가 나가면 족보 풀던 기록이 다 사라져」).
 *
 * 판 상태를 이 브라우저에 둔다. 문항은 키만 두고 복원할 때 새로 받은 족보 문서에서 찾는다 — 그림 주소도 새것이 된다.
 * 모아풀기는 조합과 무관하게 하나(`jokbo-run:mix`), 강의 하나 족보는 칸마다 하나.
 * 새 판은 첫 답을 고를 때부터 저장해 이전 판을 대신한다. 끝 화면에 닿으면 지운다.
 *
 * 폰↔웹(docs/changes/2026-12-02-jokbo-run-sync): 판은 서버(`/api/jokbo/run`)에도 둔다. 화면은 `saveRun`·`dropRun`·`syncRun`만 부른다.
 * 로컬 사본마다 동기화 표시를 둔다 — put(아직 못 보냄: 로컬이 정본) · delete(지운 것을 아직 못 알림) · synced(서버와 같음: 서버가 정본).
 * 표시가 없는 로컬 판은 #303 때 저장된 것이다. 서버에 판이 없으면 한 번 올린다.
 */

/** 이번 판 결과 한 줄. `band`가 없으면 답만 보고 표시를 아직 안 고른 것. `before`: 표시 고르기 직전 값(Z용). */
export type RunResult = { item: JokboItem; verdict: Verdict; picked: number[]; band?: Shown; before?: JokboBand | null };

export type SavedResult = { id: string; verdict: Verdict; picked: number[]; band?: Shown; before?: JokboBand | null };

export type SavedRun = {
  v: 1;
  /** 이 판의 시간표 칸. 모아풀기는 고른 순서 그대로(주소 `?e=`). */
  eventIds: string[];
  /** 문항 키 순서. 모아풀기는 `<칸>~<ID>`. */
  items: string[];
  results: SavedResult[];
  /** 마지막 결과의 답 화면에 있다(표시 전). */
  shown: boolean;
  /** 시작 화면에서 고른 범위 전부를 푸는 판(끝에서 회독 1). */
  full: boolean;
  at: number;
};

export type Restored = { items: JokboItem[]; results: RunResult[]; shown: boolean };

export const MIX_RUN = "jokbo-run:mix";
/** 별표만 모아풀기(2026-12-03-jokbo-memo-star)의 판. 강의 모아풀기 판과 따로 둔다. */
export const STAR_RUN = "jokbo-run:starred";
/** 오답 풀기(2026-12-08-wrong-notes-redesign)의 판. 서버 `RUN_SLOT`의 `wrong`. */
export const WRONG_RUN = "jokbo-run:wrong";
/** history state 열쇠: 풀이 중이거나 「이어풀기」로 열린 화면(`runHistory.ts`). */
export const RUN_STATE = "jokboRun";
export const eventRun = (eventId: string) => `jokbo-run:event:${eventId}`;

const VERDICTS = new Set<Verdict>(["correct", "wrong", "ungraded"]);
const SHOWN = new Set<unknown>(["high", "mid", null]);
const BANDS = new Set<unknown>(["high", "mid", "low", null]);
const strings = (v: unknown): v is string[] => Array.isArray(v) && v.every(x => typeof x === "string");

/** 모양이 틀리거나 버전이 다른 값은 없는 것으로 본다. */
export function parseRun(raw: string | null): SavedRun | null {
  if (!raw) return null;
  try {
    const got = JSON.parse(raw) as Partial<SavedRun>;
    if (got.v !== 1 || !strings(got.eventIds) || !got.eventIds.length || !strings(got.items) || !got.items.length
      || !Array.isArray(got.results)) return null;
    const results: SavedResult[] = [];
    for (const r of got.results as Partial<SavedResult>[]) {
      if (!r || typeof r.id !== "string" || !VERDICTS.has(r.verdict as Verdict)
        || !Array.isArray(r.picked) || !r.picked.every(n => Number.isInteger(n))) return null;
      if (r.band !== undefined && !SHOWN.has(r.band)) return null;
      if (r.before !== undefined && !BANDS.has(r.before)) return null;
      results.push({ id: r.id, verdict: r.verdict as Verdict, picked: r.picked,
        ...(r.band !== undefined ? { band: r.band } : {}), ...(r.before !== undefined ? { before: r.before } : {}) });
    }
    return { v: 1, eventIds: got.eventIds, items: got.items, results, shown: got.shown === true, full: got.full === true,
      at: typeof got.at === "number" ? got.at : 0 };
  } catch {
    return null;
  }
}

export function readRun(key: string): SavedRun | null {
  try { return parseRun(localStorage.getItem(key)); } catch { return null; }
}

export function writeRun(key: string, run: Omit<SavedRun, "v" | "at">) {
  try { localStorage.setItem(key, JSON.stringify({ v: 1, ...run, at: Date.now() })); } catch { /* 저장소가 막혀 있으면 이어풀기 없이 */ }
}

export function clearRun(key: string) {
  try { localStorage.removeItem(key); } catch { /* 무시 */ }
}

/** 판 상태 → 저장 값. */
export function toSaved(eventIds: string[], items: JokboItem[], results: RunResult[], shown: boolean, full: boolean): Omit<SavedRun, "v" | "at"> {
  return {
    eventIds, items: items.map(it => it.id), shown, full,
    results: results.map(r => ({ id: r.item.id, verdict: r.verdict, picked: r.picked,
      ...(r.band !== undefined ? { band: r.band } : {}), ...(r.before !== undefined ? { before: r.before } : {}) })),
  };
}

/** 지금 문항 번호와 전체 수(「이어풀기 k / N」). */
export function runPosition(run: SavedRun): { at: number; total: number } {
  const rated = run.results.filter(r => r.band !== undefined).length;
  return { at: Math.min(rated + 1, run.items.length), total: run.items.length };
}

/**
 * 저장 값 → 판. `find`는 새로 받은 문서에서 키로 문항을 찾는다.
 * 없어진 문항은 빼고, 결과는 문항 순서와 맞는 데까지만 쓴다. 표시 전 결과는 마지막 하나만 둔다.
 * 남은 문항이 없거나 이미 끝까지 푼 판이면 null.
 */
export function restoreRun(run: SavedRun, find: (id: string) => JokboItem | undefined): Restored | null {
  const items = run.items.map(find).filter((it): it is JokboItem => Boolean(it));
  const byId = new Map(items.map(it => [it.id, it]));
  const results: RunResult[] = [];
  for (const r of run.results) {
    const item = byId.get(r.id);
    if (!item) continue; // 없어진 문항의 결과
    if (items[results.length]?.id !== item.id) break; // 순서가 어긋나면 여기까지
    results.push({ item, verdict: r.verdict, picked: r.picked,
      ...(r.band !== undefined ? { band: r.band } : {}), ...(r.before !== undefined ? { before: r.before } : {}) });
    if (r.band === undefined) break; // 표시 전 결과 뒤는 있을 수 없다
  }
  const last = results[results.length - 1];
  const shown = Boolean(last && last.band === undefined);
  const rated = results.filter(r => r.band !== undefined).length;
  if (!items.length || (!shown && rated >= items.length)) return null;
  return { items, results, shown };
}

/** 칸 목록이 같은 묶음인가(순서 무관). */
export function sameEvents(a: string[], b: string[]): boolean {
  const x = new Set(a);
  return x.size === new Set(b).size && b.every(id => x.has(id));
}

// ─────────────────────────────────────────────── 서버 동기화(폰↔웹)

/** 서버 이어풀기 판. `runSync.ts`가 API로 채운다. 없으면 이 브라우저에만 둔다. */
export type RunRemote = {
  get: (slot: string) => Promise<unknown>;
  put: (slot: string, run: SavedRun) => Promise<void>;
  del: (slot: string) => Promise<void>;
};
type Mark = "put" | "delete" | "synced";

let remote: RunRemote | null = null;
export function setRunRemote(next: RunRemote | null) { remote = next; }

export const PUSH_DELAY_MS = 1500;
const MARK = "jokbo-run-sync:";
const timers = new Map<string, ReturnType<typeof setTimeout>>();
/** 로컬 열쇠(`jokbo-run:mix`) → 서버 자리(`mix`). */
export const slotOf = (key: string) => key.slice("jokbo-run:".length);

function rawRun(key: string): string | null {
  try { return localStorage.getItem(key); } catch { return null; }
}
function readMark(key: string): Mark | null {
  try {
    const got = localStorage.getItem(MARK + key);
    return got === "put" || got === "delete" || got === "synced" ? got : null;
  } catch { return null; }
}
function setMark(key: string, mark: Mark | null) {
  try { if (mark) localStorage.setItem(MARK + key, mark); else localStorage.removeItem(MARK + key); } catch { /* 무시 */ }
}
function cancelPush(key: string) {
  const timer = timers.get(key);
  if (timer !== undefined) clearTimeout(timer);
  timers.delete(key);
}

/** 판 저장: 이 브라우저에 바로, 서버에는 잠깐 모아서. */
export function saveRun(key: string, run: Omit<SavedRun, "v" | "at">) {
  writeRun(key, run);
  setMark(key, "put");
  if (!remote) return;
  cancelPush(key);
  timers.set(key, setTimeout(() => { void pushRun(key); }, PUSH_DELAY_MS));
}

/** 못 보낸 판을 서버에 보낸다. 보내는 사이 바뀌지 않았으면 synced. */
export async function pushRun(key: string): Promise<void> {
  cancelPush(key);
  if (!remote || readMark(key) !== "put") return;
  const raw = rawRun(key);
  const run = parseRun(raw);
  if (!run) return;
  try {
    await remote.put(slotOf(key), run);
    if (rawRun(key) === raw && readMark(key) === "put") setMark(key, "synced");
  } catch { /* 다음 저장·읽기에서 다시 */ }
}

/** 페이지를 떠날 때: 모으던 것을 바로 보낸다. */
export function flushRuns() {
  for (const key of [...timers.keys()]) void pushRun(key);
}

/** 판 지우기(끝 화면·되살릴 문항이 없음). 서버에도 알린다. */
export function dropRun(key: string) {
  cancelPush(key);
  clearRun(key);
  setMark(key, "delete");
  if (!remote) return;
  remote.del(slotOf(key)).then(() => { if (readMark(key) === "delete") setMark(key, null); }).catch(() => { /* 다음 읽기에서 다시 */ });
}

/**
 * 화면이 열릴 때: 이어 풀 판을 서버와 맞춰 돌려준다.
 * put이면 로컬이 정본(다시 보낸다), delete면 판 없음(다시 지운다), synced면 서버가 정본.
 * 서버를 못 읽으면 로컬 판. 읽는 사이 이 기기에서 저장·지우기가 있었으면 그쪽이 정본.
 */
export async function syncRun(key: string): Promise<SavedRun | null> {
  const mark = readMark(key);
  if (!remote) return readRun(key);
  if (mark === "put") { void pushRun(key); return readRun(key); }
  const slot = slotOf(key);
  if (mark === "delete") {
    try { await remote.del(slot); if (readMark(key) === "delete") setMark(key, null); } catch { /* 다음에 */ }
    return readRun(key);
  }
  const before = rawRun(key);
  let got: unknown;
  try { got = await remote.get(slot); } catch { return readRun(key); }
  if (readMark(key) !== mark || rawRun(key) !== before) return readRun(key);
  const server = got ? parseRun(JSON.stringify(got)) : null;
  if (server) {
    try { localStorage.setItem(key, JSON.stringify(server)); } catch { /* 무시 */ }
    setMark(key, "synced");
    return server;
  }
  const local = parseRun(before);
  if (local && mark === null) { // #303 때 이 브라우저에만 둔 판: 한 번 올린다
    setMark(key, "put");
    void pushRun(key);
    return local;
  }
  clearRun(key);
  setMark(key, null);
  return null;
}
