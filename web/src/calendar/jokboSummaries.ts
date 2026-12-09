import { useEffect, useState } from "react";
import { api, ApiError } from "../api";
import type { JokboSummary } from "../types/jokbo";

/**
 * 시간표 칸 → 족보 요약(2026-12-09-jokbo-panel-instant).
 *
 * 강의 패널을 열면 족보 칸이 잠깐 없다가 생겼다(사용자 12-09). 패널이 열린 뒤에야 칸 하나의 요약을
 * 받았기 때문이다. 이제 캘린더·학습 현황이 보이는 칸들의 요약을 한 번에(`POST /api/jokbo/summaries`) 받아
 * 여기 두고, 패널은 처음 그릴 때부터 이 값을 쓴다.
 *
 * 값: 요약 = 족보가 있다 · null = 이 사람에게 보이는 족보가 없다(확인함) · 키 없음 = 아직 모른다.
 */
const known = new Map<string, JokboSummary | null>();
const listeners = new Set<() => void>();

function notify() { for (const listener of listeners) listener(); }

export function knownJokbo(eventId: string): JokboSummary | null | undefined {
  return known.get(eventId);
}

/** 여러 칸 요약의 답을 적는다. 물어본 칸 중 답에 없는 칸은 「없음」이다. */
export function rememberJokbo(asked: string[], summaries: JokboSummary[]) {
  for (const id of asked) known.set(id, null);
  for (const summary of summaries) known.set(summary.eventId, summary);
  notify();
}

function rememberOne(eventId: string, summary: JokboSummary | null) {
  if (known.get(eventId) === summary) return;
  known.set(eventId, summary);
  notify();
}

/** 보이는 칸들의 족보 요약을 미리 받는다. 실패하면 그 묶음은 「모름」으로 남고 패널이 따로 묻는다. */
export function usePrefetchJokbo(eventIds: string[]) {
  const signature = [...new Set(eventIds)].sort().join(",");
  useEffect(() => {
    const ids = signature ? signature.split(",") : [];
    if (!ids.length) return;
    let alive = true;
    void (async () => {
      for (let i = 0; i < ids.length && alive; i += 200) {
        const part = ids.slice(i, i + 200);
        try {
          const got = await api<{ summaries: JokboSummary[] }>("/api/jokbo/summaries",
            { method: "POST", body: JSON.stringify({ eventIds: part }) });
          rememberJokbo(part, got.summaries);
        } catch (cause) {
          console.warn("jokbo summaries", cause);
        }
      }
    })();
    return () => { alive = false; };
  }, [signature]);
}

/**
 * 한 칸의 족보 요약. 미리 받은 값으로 바로 그리고, 그 칸 하나를 다시 물어 새로 올라온 족보도 놓치지 않는다.
 * `undefined`는 아직 모름(미리 받기도, 칸 요청도 답이 오기 전).
 */
export function useJokboSummary(eventId: string): JokboSummary | null | undefined {
  const [summary, setSummary] = useState(() => knownJokbo(eventId));

  useEffect(() => {
    setSummary(knownJokbo(eventId));
    const listener = () => setSummary(knownJokbo(eventId));
    listeners.add(listener);
    return () => { listeners.delete(listener); };
  }, [eventId]);

  useEffect(() => {
    let alive = true;
    api<JokboSummary>(`/api/jokbo/events/${encodeURIComponent(eventId)}/summary`)
      .then(got => { if (alive) rememberOne(eventId, got); })
      .catch((cause: unknown) => {
        // 없음(404)은 조용히 — 족보가 없는 칸이 대부분이다.
        if (cause instanceof ApiError && cause.status === 404) { if (alive) rememberOne(eventId, null); }
        else console.warn("jokbo summary", cause);
      });
    return () => { alive = false; };
  }, [eventId]);

  return summary;
}
