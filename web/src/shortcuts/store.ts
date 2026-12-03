import { useEffect, useState } from "react";
import { api } from "../api";
import { auth } from "../supabase";
import { resolveBindings, type Bindings, type Overrides } from "./catalog";

/**
 * 내 단축키(2026-12-03 사용자 「서버에 저장해줘」, docs/changes/2026-12-03-custom-shortcuts).
 * 계정 단위로 서버(`/api/me/shortcuts`)에 저장한다 — 기본값에서 바꾼 행동만. 정본은 서버다.
 *
 * 이 브라우저에도 마지막으로 읽은 값을 계정 ID와 함께 둔다. 풀이 화면이 뜨는 순간부터 내 키로 듣게 하려는 것이고
 * (서버 응답 전 몇 초 동안 기본 키로 Again·Easy가 뒤바뀌어 눌리지 않게), 서버 값이 오면 그것으로 바꾼다.
 * 서버를 못 읽으면 이 보관본(없으면 기본값)으로 듣고, 지정 창은 저장을 막는다 — 못 읽은 채 저장하면 서버 값을 덮는다.
 */
const PATH = "/api/me/shortcuts";
const EVENT = "studyez-shortcuts";
const CACHE = "studyez:shortcuts";

let overrides: Overrides = {};
let bindings: Bindings = resolveBindings({});
/** 서버 값을 읽은 계정. 빈 문자열이면 아직 못 읽었다. */
let loadedFor = "";
let loading: Promise<void> | null = null;

function clean(value: unknown): Overrides {
  const out: Overrides = {};
  if (!value || typeof value !== "object" || Array.isArray(value)) return out;
  for (const [id, keys] of Object.entries(value as Record<string, unknown>)) {
    if (Array.isArray(keys)) out[id] = keys.filter((key): key is string => typeof key === "string");
  }
  return out;
}

function apply(next: Overrides) {
  overrides = next;
  bindings = resolveBindings(next);
  window.dispatchEvent(new Event(EVENT));
}

async function owner(): Promise<string> {
  try {
    const { data } = (await auth?.getSession()) ?? { data: { session: null } };
    return data.session?.user.id ?? "local";
  } catch { return "local"; }
}

function readCache(who: string): Overrides | null {
  try {
    const saved = JSON.parse(localStorage.getItem(CACHE) ?? "null") as { owner?: string; bindings?: unknown } | null;
    return saved && saved.owner === who ? clean(saved.bindings) : null;
  } catch { return null; }
}
function writeCache(who: string, value: Overrides) {
  try { localStorage.setItem(CACHE, JSON.stringify({ owner: who, bindings: value })); } catch { /* 다음에는 서버 값이 올 때까지 기본 키로 듣는다. */ }
}

/** 서버에서 읽는다. 이미 이 계정 것을 읽었으면 아무것도 안 한다. 실패하면 다음 호출이 다시 읽는다. */
export function loadShortcuts(): Promise<void> {
  loading ??= (async () => {
    const who = await owner();
    if (loadedFor === who) return;
    if (loadedFor) { loadedFor = ""; apply({}); }   // 같은 탭에서 계정이 바뀌었다 — 앞 사람 키로 듣지 않는다.
    const cached = readCache(who);
    if (cached) apply(cached);
    const got = await api<{ bindings: unknown }>(PATH);
    apply(clean(got.bindings));
    writeCache(who, overrides);
    loadedFor = who;
  })().catch(() => { /* 보관본이나 기본값으로 듣는다. */ }).finally(() => { loading = null; });
  return loading;
}

export const shortcutsLoaded = () => !!loadedFor;

/** 바꾼 것 전체를 저장한다. 화면은 바로 새 키로 듣고, 저장이 실패하면 앞 값으로 돌아가며 오류를 던진다. */
export async function saveShortcuts(next: Overrides): Promise<void> {
  if (!loadedFor) throw new Error("단축키 설정을 아직 불러오지 못했습니다.");
  const before = overrides, who = loadedFor;
  apply(next);
  try {
    const saved = await api<{ bindings: unknown }>(PATH, { method: "PUT", body: JSON.stringify({ bindings: next }) });
    apply(clean(saved.bindings));
    writeCache(who, overrides);
  } catch (cause) {
    apply(before);
    throw cause;
  }
}

/** 지금 듣는 키(행동 ID → 키 목록)와 내가 바꾼 것. 바뀌면 다시 그린다. */
export function useShortcuts(): { bindings: Bindings; overrides: Overrides; loaded: boolean } {
  const [, bump] = useState(0);
  useEffect(() => {
    const onChange = () => bump(n => n + 1);
    window.addEventListener(EVENT, onChange);
    void loadShortcuts().then(onChange);
    return () => window.removeEventListener(EVENT, onChange);
  }, []);
  return { bindings, overrides, loaded: !!loadedFor };
}
