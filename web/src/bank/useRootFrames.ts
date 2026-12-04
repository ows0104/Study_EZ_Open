import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { api } from '../api';
import { SlidePreloader } from '../slidePreload';
import type { RootFrame, RootPdfSlide } from '../types/rootLearning';

const AHEAD = 3;
const BATCH = 4;

/**
 * Read-only look-ahead of a session's fixed task list (GET …/prepare records nothing).
 * Frames are what Space and a rating draw at once; the event is confirmed behind them.
 * Images and the first reference slide of each frame are fetched and drawn while the
 * learner is still thinking about the current question.
 */
export function useRootFrames(sessionId: string | undefined) {
  const frames = useRef(new Map<number, RootFrame>());
  const inflight = useRef(new Set<number>());
  const live = useRef(sessionId);
  const images = useMemo(() => new SlidePreloader(), []);
  const [, changed] = useState(0);
  useEffect(() => {
    live.current = sessionId;
    frames.current = new Map();
    inflight.current = new Set();
  }, [sessionId]);
  const ensure = useCallback((position: number, count: number) => {
    const sid = sessionId;
    if (!sid) return;
    let start = -1;
    for (let p = position; p < Math.min(position + AHEAD, count); p++) {
      if (!frames.current.has(p)) { start = p; break; }
    }
    if (start < 0 || [...inflight.current].some(p => p <= start && start < p + BATCH)) return;
    // forget 뒤에 도착한 옛 응답은 버린다: 제외·수정 전에 받은 문면이다.
    const target = frames.current, pending = inflight.current;
    pending.add(start);
    api<{ sessionId: string; frames: RootFrame[] }>(`/api/root-learning/sessions/${encodeURIComponent(sid)}/prepare?start=${start}&count=${BATCH}`)
      .then(result => {
        if (live.current !== sid || frames.current !== target) return;
        for (const frame of result.frames) target.set(frame.position, frame);
        warm(result.frames, images);
        changed(value => value + 1);
      })
      .catch(() => {}) // A miss falls back to confirming the event, then reading the session.
      .finally(() => pending.delete(start));
  }, [sessionId, images]);
  const get = useCallback((position: number) => frames.current.get(position), []);
  /** 개인 수정 뒤: 미리 받은 문항·답이 옛 문면이다. 다음 ensure가 새로 받는다. */
  const forget = useCallback(() => { frames.current = new Map(); inflight.current = new Set(); }, []);
  return { get, ensure, forget };
}

/** 미리 받은 문항의 그림·첫 슬라이드를 데운다. 모아풀기(RootBatch)도 같은 것을 쓴다. */
export function warm(frames: RootFrame[], images: SlidePreloader) {
  const urls: string[] = [];
  const pdf: RootPdfSlide[] = [];
  for (const frame of frames) {
    if (!frame.task) continue;
    urls.push(...(frame.task.question.stimuli ?? []).map(s => s.url));
    urls.push(...frame.task.answer.slides.filter(s => s.primary).map(s => s.url));
    // 답을 열면 먼저 보이는 한 장: 족보 핵심이 있으면 그것, 아니면 강의록 첫 장(핵심이 앞에 온다).
    const first = frame.task.answer.jokboPdfSlides?.find(s => s.primary) ?? frame.task.answer.pdfSlides?.[0];
    if (first) pdf.push(first);
  }
  images.warm(urls);
  if (pdf.length) void import('./RootPdfSlides').then(m => m.prewarmPdfSlides(pdf)).catch(() => {});
}
