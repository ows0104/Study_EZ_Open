import type { JokboBand, JokboItem } from "../types/jokbo";
import type { Shown } from "./marks";
import type { Verdict } from "./selection";

/**
 * 족보 이어풀기(docs/changes/2026-12-01-jokbo-resume, 사용자 「하다가 나가면 족보 풀던 기록이 다 사라져」).
 *
 * 판 상태를 이 브라우저에 둔다. 문항은 키만 두고 복원할 때 새로 받은 족보 문서에서 찾는다 — 그림 주소도 새것이 된다.
 * 모아풀기는 조합과 무관하게 하나(`jokbo-run:mix`), 강의 하나 족보는 칸마다 하나.
 * 새 판은 첫 답을 고를 때부터 저장해 이전 판을 대신한다. 끝 화면에 닿으면 지운다.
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
