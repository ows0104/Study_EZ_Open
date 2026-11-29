import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api";
import { jobMoving, mainQuizLine } from "../jobProgress";
import type { DeckWatch, DeckWatchRunner } from "../types/jobs";

/** 단계는 10~15분마다 바뀌고 끝날 시각은 시각으로 적으므로, 1분에 한 번이면 충분하다. */
export const MAIN_QUIZ_WATCH_MS = 60_000;

/**
 * 학생이 보는 Main-Quiz 생성 진행 — 지금 단계와 끝날 시각만. 누를 자리는 없다.
 *
 * 2026-11-29 사용자 「다른 일반 사용자도 사이트에서 퀴즈 만드는게 … 현재 어떤 단계 상태에 있는지, 언제쯤 끝날지」.
 * 관리자는 `RootGenerationPanel`을 본다. 읽는 곳은 예습 칸과 같은 학생용 경로(`deck-job?kind=bank`)라
 * 누가 요청했는지는 서버가 애초에 안 준다(`watch_row`).
 */
export function MainQuizWatch({ subject, runId, onDone }: { subject: string; runId: string; onDone: () => void }) {
  const [state, setState] = useState<{ job: DeckWatch | null; runner: DeckWatchRunner | null; readAt: number }>(
    { job: null, runner: null, readAt: 0 });
  const load = useCallback(() => {
    api<{ job: DeckWatch | null; runner: DeckWatchRunner | null }>(
      `/api/lectures/${encodeURIComponent(subject)}/${encodeURIComponent(runId)}/deck-job?kind=bank`)
      .then((answer) => setState({ ...answer, readAt: Date.now() }))
      // 진행을 못 읽으면 줄을 안 세운다. 공부하기 칸은 그대로다.
      .catch(() => {});
  }, [subject, runId]);
  useEffect(load, [load]);
  const moving = jobMoving(state.job);
  useEffect(() => {
    if (!moving) return;
    const timer = window.setInterval(load, MAIN_QUIZ_WATCH_MS);
    return () => window.clearInterval(timer);
  }, [moving, load]);
  // 끝나면 공부하기 칸을 다시 읽는다 — 새 문항이 도착했는데 「아직 없습니다」가 남아 있으면 안 된다.
  const wasMoving = useRef(false);
  useEffect(() => {
    if (wasMoving.current && !moving) onDone();
    wasMoving.current = moving;
  }, [moving, onDone]);
  const line = state.job ? mainQuizLine(state.job, state.runner, state.readAt) : "";
  return line ? <p className="panel-hint" role="status">Main-Quiz {line}</p> : null;
}
