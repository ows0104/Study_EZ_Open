import type { CalendarEntry } from "./entries";
import type { DisplayInfo } from "./kinds";

/**
 * 블럭 예습 링크 일괄 만들기(2026-12-05 사용자 지시: 「블럭 전체의 예습 링크를 1분 딜레이로」).
 *
 * 하는 일은 강의 패널의 「자동전송」과 같다. 사람이 강의마다 누르던 것을 차례로,
 * 한 편 보낸 뒤 60초를 쉬고 다음 편을 보낸다. 링크 회수·저장은 원래 길(확장 → 캘린더의
 * `usePreviewLink`)이 그대로 한다.
 *
 * 이 파일은 고르기·순서만 들고 화면·API에 기대지 않는다 — 검사가 그대로 읽는다.
 */
export const BLOCK_PREVIEW_GAP_MS = 60_000;

/**
 * - `make`: 링크가 없고 작년 필기가 있다 — 만든다.
 * - `remake`: 링크가 있고 작년 필기가 있다 — 새 대화로 다시 만들어 링크를 바꿀 수 있다(2026-12-08 사용자
 *   「예습 링크가 다 Work로 만들어져 못 쓰게 됐다… 한 번에 다시 만들기」, docs/changes/2026-12-08-block-preview-remake).
 * - `linked`: 링크가 있지만 작년 필기가 없다 — 다시 만들 재료가 없으니 그대로 둔다.
 * - `no-notes`: 링크도 작년 필기도 없다.
 */
export type BlockPreviewStatus = "make" | "remake" | "linked" | "no-notes";

export type BlockPreviewTarget = {
  subject: string;
  runId: string;
  title: string;
  date: string;
  startTime: string;
  /** 칸의 짧은 이름(「12」·「실습 3」·「TBL 2」). */
  code: string;
  status: BlockPreviewStatus;
};

/**
 * 블럭 안에서 오늘(학습일) 이후의 강의를 시간순으로 고른다.
 *
 * - 지난 강의는 넣지 않는다(지나간 것은 일감이 아니다).
 * - 이미 기본 링크가 있으면 `remake`(작년 필기가 없으면 `linked`), 링크도 필기도 없으면 `no-notes`.
 *   `linked`·`no-notes`는 보이되 보내지 않는다.
 * - 한 강의가 여러 칸에 붙어 있어도 한 번만 센다.
 *
 * `blockKey`는 블럭 이름의 표기 차이(띄어쓰기 등)를 지우는 함수다(`studyBlockKey`).
 */
export function blockPreviewTargets(
  entries: CalendarEntry[],
  info: Map<string, DisplayInfo>,
  block: string,
  fromDateKey: string,
  blockKey: (name: string) => string = (name) => name,
): BlockPreviewTarget[] {
  const want = blockKey(block);
  if (!want) return [];
  const seen = new Set<string>();
  const out: BlockPreviewTarget[] = [];
  const sorted = [...entries].sort((a, b) => a.date.localeCompare(b.date) || a.startTime.localeCompare(b.startTime));
  for (const entry of sorted) {
    const shown = info.get(entry.id);
    if (!shown?.block || blockKey(shown.block) !== want) continue;
    if (entry.date < fromDateKey) continue;
    for (const lecture of entry.lectures) {
      const key = `${lecture.subject}/${lecture.runId}`;
      if (seen.has(key)) continue;
      seen.add(key);
      out.push({
        subject: lecture.subject,
        runId: lecture.runId,
        title: lecture.title || entry.detail || entry.title,
        date: entry.date,
        startTime: entry.startTime,
        code: shown.code,
        status: lecture.marks.preview
          ? lecture.marks.notesPrev ? "remake" : "linked"
          : lecture.marks.notesPrev ? "make" : "no-notes",
      });
    }
  }
  return out;
}

/** 한 편을 보낸 결과. `sent`일 때만 다음 편 전에 쉰다. */
export type SendOutcome = { kind: "sent" } | { kind: "skipped"; reason: string };

export type BlockPreviewReport =
  | { index: number; phase: "sending" }
  | { index: number; phase: "sent" }
  | { index: number; phase: "skipped"; reason: string }
  | { index: number; phase: "failed"; reason: string }
  | { index: number; phase: "waiting"; until: number };

/**
 * 차례로 보낸다.
 *
 * - 보낸 편 뒤에만 `gapMs`를 쉰다. 건너뛴 편(그새 링크가 생겼거나 필기가 준비 안 됨)은 쉬지 않는다.
 * - 마지막 편 뒤에는 쉬지 않는다.
 * - **실패하면 멈춘다.** 확장이 응답하지 않는 것 같은 실패는 다음 편에서도 같으므로,
 *   남은 편을 줄줄이 실패로 찍지 않는다. 다시 시작하면 아직 안 보낸 편부터 간다.
 * - `stopped()`가 참이면 다음 편을 시작하지 않는다. 쉬는 중에 멈추는 것은 `wait`가 일찍 끝나서 한다.
 */
export async function runBlockPreview<T>(
  items: T[],
  options: {
    send: (item: T) => Promise<SendOutcome>;
    wait: (ms: number) => Promise<void>;
    stopped: () => boolean;
    report: (report: BlockPreviewReport) => void;
    now?: () => number;
    gapMs?: number;
  },
): Promise<"done" | "stopped" | "failed"> {
  const gap = options.gapMs ?? BLOCK_PREVIEW_GAP_MS;
  const now = options.now ?? Date.now;
  for (let index = 0; index < items.length; index += 1) {
    if (options.stopped()) return "stopped";
    options.report({ index, phase: "sending" });
    let outcome: SendOutcome;
    try {
      outcome = await options.send(items[index]);
    } catch (cause) {
      options.report({ index, phase: "failed", reason: (cause as Error)?.message || String(cause) });
      return "failed";
    }
    if (outcome.kind === "skipped") {
      options.report({ index, phase: "skipped", reason: outcome.reason });
      continue;
    }
    options.report({ index, phase: "sent" });
    const last = index === items.length - 1;
    if (!last && gap > 0) {
      if (options.stopped()) return "stopped";
      options.report({ index, phase: "waiting", until: now() + gap });
      await options.wait(gap);
    }
  }
  return options.stopped() ? "stopped" : "done";
}
