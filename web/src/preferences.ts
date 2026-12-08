import { useCallback, useSyncExternalStore } from "react";
import { api, ApiError } from "./api";
import { auth } from "./supabase";

/**
 * 화면 스위치·보기 선택을 **계정마다** 기억한다(2026-12-08 사용자 「모든 스위치는… 개인별로 값을 저장」,
 * docs/changes/2026-12-08-account-switches. 처음은 2026-11-11 「그 사람이 누른 값이 기본으로 유지」).
 *
 * 정본은 서버(`/api/me/preferences`, 키 → 짧은 글자)다. 이 브라우저의 localStorage에는 같은 키로 사본을 둔다 —
 * 화면이 뜨는 순간부터 지난번 값으로 그리고, 서버 값이 오면 그것으로 바꾼다.
 * 누르면 화면·사본을 바로 바꾸고 그 키만 서버에 보낸다. 못 보낸 키는 적어 두었다가 다음에 다시 보낸다.
 * 서버에 값이 없는 키는 이 브라우저의 값을 올린다(계정 저장 전에 눌러 둔 값을 잃지 않게).
 *
 * 새 스위치는 `<Toggle>`(src/Toggle.tsx) + `useFlagPreference`로 만든다. 저장을 따로 짜지 않는다.
 */
const PATH = "/api/me/preferences";
const OWNER = "studyez:prefs-owner";
const KEYS = "studyez:prefs-keys";
const DIRTY = "studyez:prefs-dirty";
const KEY_SHAPE = /^[A-Za-z][A-Za-z0-9:._-]{0,63}$/;
const VALUE_SHAPE = /^[A-Za-z0-9:._-]{1,64}$/;
const RETRY_MS = 5_000;

/** 저장소가 막힌 브라우저에서 이번 화면 동안 고른 값. */
const memory = new Map<string, string>();
const listeners = new Set<() => void>();
/** 서버에서 읽은 값. null이면 아직 못 읽었다. */
let server: Record<string, string> | null = null;
let loading: Promise<void> | null = null;
let failedAt = 0;
let pushing = false;

function getItem(key: string): string | null {
  try { return localStorage.getItem(key); } catch { return null; }
}
function setItem(key: string, value: string | null) {
  try { if (value === null) localStorage.removeItem(key); else localStorage.setItem(key, value); } catch { /* 이번 화면에서만 유지 */ }
}
function readList(name: string): Set<string> {
  try {
    const got = JSON.parse(getItem(name) ?? "[]") as unknown;
    return new Set(Array.isArray(got) ? got.filter((key): key is string => typeof key === "string") : []);
  } catch { return new Set(); }
}
const writeList = (name: string, keys: Set<string>) => setItem(name, keys.size ? JSON.stringify([...keys]) : null);

/** 이 브라우저가 한 번이라도 읽거나 쓴 키. 계정이 바뀌면 이 키들의 사본을 지운다. */
const tracked = readList(KEYS);
/** 아직 서버에 못 보낸 키. */
const dirty = readList(DIRTY);

function emit() {
  for (const listener of listeners) listener();
}

function raw(key: string): string | null {
  return memory.get(key) ?? getItem(key);
}

function track(key: string) {
  if (tracked.has(key)) return;
  tracked.add(key);
  // 읽는 도중(그리는 중)에는 저장소를 건드리지 않는다.
  setTimeout(() => { writeList(KEYS, tracked); adopt(key); }, 0);
}

/** 서버에 없는 키인데 이 브라우저에 값이 있으면 그 값을 올린다. */
function adopt(key: string) {
  if (!server || key in server || dirty.has(key)) return;
  const value = raw(key);
  if (value === null || !KEY_SHAPE.test(key) || !VALUE_SHAPE.test(value)) return;
  dirty.add(key);
  writeList(DIRTY, dirty);
  void push();
}

async function owner(): Promise<string> {
  try {
    const { data } = (await auth?.getSession()) ?? { data: { session: null } };
    return data.session?.user.id ?? "local";
  } catch { return "local"; }
}

async function push(): Promise<void> {
  if (pushing || !dirty.size) return;
  pushing = true;
  const sent: Record<string, string | null> = {};
  for (const key of dirty) sent[key] = raw(key);
  try {
    const got = await api<{ values: Record<string, string> }>(PATH, { method: "PATCH", body: JSON.stringify({ values: sent }) });
    if (server) server = got.values;
    for (const [key, value] of Object.entries(sent)) if (raw(key) === value) dirty.delete(key);
    writeList(DIRTY, dirty);
  } catch (cause) {
    // 서버가 모양을 거절한 값은 다시 보내도 같다. 그 밖(끊김·로그인 전)은 적어 둔 채 다음에 다시 보낸다.
    if (cause instanceof ApiError && cause.status === 422) { dirty.clear(); writeList(DIRTY, dirty); }
    pushing = false;
    return;
  }
  pushing = false;
  if (dirty.size) void push();
}

/** 서버 값을 읽어 온다. 화면당 한 번이고, 실패하면 조금 뒤 다시 읽는다. 그동안은 이 브라우저의 사본으로 그린다. */
export function loadPreferences(): Promise<void> {
  if (server || (failedAt && Date.now() - failedAt < RETRY_MS)) return loading ?? Promise.resolve();
  loading ??= (async () => {
    const who = await owner();
    const got = await api<{ values: Record<string, string> }>(PATH);
    const before = getItem(OWNER);
    if (before && before !== who) {
      // 같은 브라우저에 다른 계정이 들어왔다 — 앞 사람의 사본과 못 보낸 값을 버린다.
      for (const key of tracked) { setItem(key, null); memory.delete(key); }
      dirty.clear();
      writeList(DIRTY, dirty);
    }
    setItem(OWNER, who);
    server = got.values ?? {};
    for (const [key, value] of Object.entries(server)) {
      if (dirty.has(key) || typeof value !== "string") continue;
      tracked.add(key);
      memory.delete(key);
      setItem(key, value);
    }
    writeList(KEYS, tracked);
    for (const key of [...tracked]) adopt(key);
    failedAt = 0;
    emit();
    void push();
  })().catch(() => { failedAt = Date.now(); }).finally(() => { loading = null; });
  return loading;
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  void loadPreferences();
  return () => { listeners.delete(listener); };
}
/** 값이 바뀌면(누름·서버 값 도착·다른 탭) 부른다. 여러 키를 한꺼번에 읽는 화면(settings/orderPrefs.ts)이 쓴다. */
export const subscribePreferences = subscribe;

if (typeof window !== "undefined") {
  // 다른 탭에서 누른 값.
  window.addEventListener("storage", (event) => { if (event.key === null || tracked.has(event.key)) emit(); });
}

export function readPreference<T extends string>(key: string, fallback: T, allowed: readonly T[]): T {
  track(key);
  const value = raw(key);
  return value !== null && (allowed as readonly string[]).includes(value) ? (value as T) : fallback;
}

export function savePreference(key: string, value: string) {
  track(key);
  memory.set(key, value);
  setItem(key, value);
  if (getItem(key) === value) memory.delete(key);
  if (KEY_SHAPE.test(key) && VALUE_SHAPE.test(value)) {
    dirty.add(key);
    writeList(DIRTY, dirty);
    void push();
  }
  emit();
}

export function usePreference<T extends string>(key: string, fallback: T, allowed: readonly T[]) {
  // 값이 글자라 같은 값이면 다시 그리지 않는다.
  const value = useSyncExternalStore(subscribe, () => readPreference(key, fallback, allowed));
  const change = useCallback((next: T) => savePreference(key, next), [key]);
  return [value, change] as const;
}

/** 켜짐/꺼짐 스위치. "1"/"0"으로 저장한다. `on`/`off`는 옛 키가 쓰던 글자를 그대로 이을 때만 준다. */
export function useFlagPreference(key: string, fallback = false, on: string = "1", off: string = "0") {
  const [value, change] = usePreference<string>(key, fallback ? on : off, [on, off]);
  const set = useCallback((next: boolean) => change(next ? on : off), [change, on, off]);
  return [value === on, set] as const;
}

export const readFlagPreference = (key: string, fallback = false, on: string = "1", off: string = "0") =>
  readPreference<string>(key, fallback ? on : off, [on, off]) === on;
