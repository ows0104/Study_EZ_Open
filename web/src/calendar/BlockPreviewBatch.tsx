import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api";
import { studyBlockKey } from "../bank/studyBlocks";
import { extensionCompatible, extensionInstalled, requestPreview, usePreviewVersion } from "../bridge/previewBridge";
import { AUTO_SEND_MIN_VERSION, BACKGROUND_TAB_MIN_VERSION } from "../bridge/version";
import { renderPreviewPrompt } from "../lecture/previewPrompt";
import { lectureBase, previewFiles } from "../lecture/previewRequest";
import { readSharedPreviewPrompt } from "../lecture/useSharedPreviewPrompt";
import type { LectureDetail } from "../types/lectures";
import { notePreviewAction } from "../usage";
import {
  BLOCK_PREVIEW_GAP_MS,
  blockPreviewTargets,
  runBlockPreview,
  type BlockPreviewTarget,
  type SendOutcome,
} from "./blockPreview";
import type { CalendarEntry } from "./entries";
import type { DisplayInfo } from "./kinds";
import "../styles/blockPreview.css";

type RowState =
  | { phase: "idle" }
  | { phase: "sending" }
  | { phase: "sent" }
  | { phase: "skipped"; reason: string }
  | { phase: "failed"; reason: string };

/**
 * 「이번 블럭 예습 링크 만들기」(관리자).
 *
 * 블럭 안 오늘 이후 강의 중 작년 필기가 있는 편을 골라, 강의 패널의 「자동전송」을 60초 간격으로
 * 차례로 누른다. 링크가 돌아와 저장되면 캘린더가 다시 읽고, 그 편의 줄이 「링크 저장됨」으로 바뀐다.
 *
 * **링크가 이미 있는 편도 처음부터 체크해 다시 만든다**(2026-12-08 사용자 「예습 링크가 다 Work로 만들어져
 * 못 쓰게 됐다… 한 번에 다시 만들기」, 범위는 오늘 이후·처음부터 모두 체크). 강의 패널의 「자동전송」 →
 * 「다시 만들기」 확인과 같은 일이다. 이미 만든 예습 퀴즈는 링크가 바뀌어도 저절로 다시 만들지 않는다
 * (서버 `put_preview`, docs/changes/2026-12-08-no-auto-remake). 다시 만든 편은 링크 주소가 바뀐 것을
 * 강의 상세로 확인해 「새 링크 저장됨」으로 바꾼다.
 *
 * GPT 탭은 뒤에서 연다(브리지 1.3.26부터). 자동전송 동의가 아직 없는 Chrome이면 확장이
 * 첫 탭을 앞에 띄워 동의를 받는다.
 *
 * **이 화면이 순서를 쥔다.** 캘린더를 떠나거나 탭을 닫으면 다음 편을 보내지 않는다.
 * 이미 보낸 편은 확장이 끝까지 처리한다.
 */
export function BlockPreviewBatch({
  block,
  entries,
  info,
  todayKey,
  onClose,
}: {
  block: string;
  entries: CalendarEntry[];
  info: Map<string, DisplayInfo>;
  todayKey: string;
  onClose: () => void;
}) {
  // 처음 연 때의 목록을 고정한다. 링크가 저장되면 상태 글자만 바꾼다.
  const [targets] = useState(() => blockPreviewTargets(entries, info, block, todayKey, studyBlockKey));
  const [picked, setPicked] = useState(() => new Set(targets.filter((t) => sendable(t.status)).map(key)));
  const [rows, setRows] = useState<Record<string, RowState>>({});
  const [running, setRunning] = useState(false);
  const [until, setUntil] = useState(0);
  const [clock, setClock] = useState(() => Date.now());
  const [result, setResult] = useState("");
  const stopRef = useRef(false);
  const wakeRef = useRef<(() => void) | null>(null);
  // 다시 만들기로 보낸 편의 보내기 직전 링크. 강의 상세의 링크가 이것과 달라지면 새 링크가 저장된 것이다.
  const remadeFrom = useRef(new Map<string, { target: BlockPreviewTarget; before: string }>());
  const [renewed, setRenewed] = useState<Set<string>>(() => new Set());
  const linkVersion = usePreviewVersion();

  // 지금 캘린더에 링크가 저장된 강의. 링크가 오면 CalendarPage가 시간표를 다시 읽는다.
  const linkedNow = useMemo(() => {
    const out = new Set<string>();
    for (const entry of entries) for (const lecture of entry.lectures) if (lecture.marks.preview) out.add(key(lecture));
    return out;
  }, [entries]);

  // 확장이 링크를 저장할 때마다 다시 만들기로 보낸 편의 링크가 바뀌었는지 본다.
  // 시간표의 점(marks.preview)은 다시 만들기 전후가 같아서 그것으로는 알 수 없다.
  useEffect(() => {
    const waiting = [...remadeFrom.current.entries()].filter(([id]) => !renewed.has(id));
    if (!waiting.length) return;
    let live = true;
    void Promise.all(waiting.map(async ([id, { target, before }]) => {
      try {
        const detail = await api<LectureDetail>(lectureBase(target.subject, target.runId));
        const now = detail.preview?.shareUrl ?? "";
        return now && now !== before ? id : null;
      } catch {
        return null;
      }
    })).then((ids) => {
      const got = ids.filter((id): id is string => Boolean(id));
      if (live && got.length) setRenewed((old) => new Set([...old, ...got]));
    });
    return () => { live = false; };
  }, [linkVersion]); // 다시 만든 편이 늘 때(renewed)가 아니라 링크가 저장될 때만 본다.

  // 화면을 떠나면 멈춘다. 쉬는 중이면 바로 깨워 끝낸다.
  useEffect(() => () => {
    stopRef.current = true;
    wakeRef.current?.();
  }, []);

  // 도는 동안 탭을 닫으려 하면 한 번 묻는다.
  useEffect(() => {
    if (!running) return;
    const warn = (event: BeforeUnloadEvent) => { event.preventDefault(); };
    window.addEventListener("beforeunload", warn);
    const tick = window.setInterval(() => setClock(Date.now()), 1000);
    return () => {
      window.removeEventListener("beforeunload", warn);
      window.clearInterval(tick);
    };
  }, [running]);

  const extensionReady = extensionInstalled() && extensionCompatible(AUTO_SEND_MIN_VERSION);
  const opensBehind = extensionCompatible(BACKGROUND_TAB_MIN_VERSION);
  // 다시 시작하면 아직 안 보낸 편만 간다.
  const queue = targets.filter((t) => picked.has(key(t)) && canPick(t, linkedNow)
    && !["sent", "skipped"].includes(rows[key(t)]?.phase ?? ""));
  const remakeCount = queue.filter((t) => t.status === "remake").length;

  function wait(ms: number) {
    return new Promise<void>((resolve) => {
      const timer = window.setTimeout(done, ms);
      function done() {
        window.clearTimeout(timer);
        wakeRef.current = null;
        resolve();
      }
      wakeRef.current = done;
    });
  }

  async function start() {
    if (running || !queue.length) return;
    stopRef.current = false;
    setRunning(true);
    setResult("");
    const items = queue;
    try {
      const template = await readSharedPreviewPrompt();
      const outcome = await runBlockPreview(items, {
        send: (target) => sendOne(target, template, (before) => {
          remadeFrom.current.set(key(target), { target, before });
        }),
        wait,
        stopped: () => stopRef.current,
        report: (report) => {
          const id = key(items[report.index]);
          if (report.phase === "waiting") { setUntil(report.until); return; }
          setUntil(0);
          setRows((old) => ({ ...old, [id]: report.phase === "skipped" || report.phase === "failed"
            ? { phase: report.phase, reason: report.reason }
            : { phase: report.phase } }));
        },
      });
      setResult(outcome === "done" ? "모두 보냈습니다. 링크는 각 대화의 답이 끝나면 차례로 저장됩니다."
        : outcome === "stopped" ? "멈췄습니다. 다시 시작하면 아직 안 보낸 편부터 이어 갑니다."
          : "실패해서 멈췄습니다. 원인을 확인한 뒤 다시 시작하면 그 편부터 이어 갑니다.");
    } catch (cause) {
      setResult(`시작하지 못했습니다: ${(cause as Error).message}`);
    } finally {
      setRunning(false);
      setUntil(0);
    }
  }

  function stop() {
    stopRef.current = true;
    wakeRef.current?.();
  }

  const left = until ? Math.max(0, Math.ceil((until - clock) / 1000)) : 0;
  const makeCount = targets.filter((t) => sendable(t.status)).length;

  return (
    <section className="block-preview" aria-label={`${block} 예습 링크 만들기`}>
      <header className="block-preview-head">
        <strong>{block} 예습 링크 만들기</strong>
        <button type="button" className="block-preview-close" onClick={onClose} disabled={running} aria-label="닫기">×</button>
      </header>
      <p className="block-preview-note">
        오늘 이후 강의를 ChatGPT 공통 대화로 하나씩 자동전송합니다. 한 편 보낸 뒤 {BLOCK_PREVIEW_GAP_MS / 1000}초 쉽니다.
        링크가 이미 있는 편(「다시 만들기」)은 새 대화로 다시 만들어 모두가 보는 링크를 바꿉니다 — 그대로 두려면 체크를 푸세요.
        이미 만든 예습 퀴즈는 저절로 다시 만들지 않습니다. 도는 동안 이 캘린더 탭을 열어 두세요.{" "}
        {opensBehind
          ? "GPT 탭은 뒤에서 열립니다. 자동전송 동의를 한 적 없는 Chrome이면 첫 탭만 앞에 떠 동의를 받습니다."
          : `GPT 탭이 한 편마다 앞으로 뜹니다. 브리지 ${BACKGROUND_TAB_MIN_VERSION}부터는 뒤에서 열리고, 가려진 탭에서도 링크가 저장됩니다.`}
      </p>
      {!extensionReady ? (
        <p className="block-preview-warn">관리자용 브리지 {AUTO_SEND_MIN_VERSION} 이상이 필요합니다. 확장을 설치·다시 로드한 뒤 이 탭을 새로고침하세요.</p>
      ) : null}
      {targets.length === 0 ? <p className="block-preview-note">이 블럭에 오늘 이후 강의가 없습니다.</p> : (
        <ol className="block-preview-list">
          {targets.map((target) => {
            const id = key(target);
            const pickable = canPick(target, linkedNow);
            const done = target.status === "remake" ? renewed.has(id) : target.status === "make" && linkedNow.has(id);
            return (
              <li key={id} className={`block-preview-row is-${rowTone(target, rows[id], done)}`}>
                <label>
                  <input type="checkbox" checked={pickable && picked.has(id)} disabled={!pickable || running}
                    onChange={(event) => setPicked((old) => {
                      const next = new Set(old);
                      if (event.target.checked) next.add(id); else next.delete(id);
                      return next;
                    })} />
                  <span className="block-preview-date">{shortDate(target.date)}</span>
                  <span className="block-preview-code">{target.code}</span>
                  <span className="block-preview-title">{target.title}</span>
                </label>
                <small>{rowLabel(target, rows[id], done, pickable && picked.has(id))}</small>
              </li>
            );
          })}
        </ol>
      )}
      <footer className="block-preview-actions">
        {running ? (
          <>
            <button type="button" onClick={stop}>멈추기</button>
            <small role="status">{left ? `다음 편까지 ${left}초` : "보내는 중…"}</small>
          </>
        ) : (
          <>
            <button type="button" className="is-primary" onClick={() => void start()} disabled={!extensionReady || !queue.length}>
              {queue.length ? `${queue.length}편 시작${remakeCount ? ` (다시 만들기 ${remakeCount}편)` : ""}`
                : makeCount ? "보낼 편이 없습니다" : "만들 편이 없습니다"}
            </button>
            {result ? <small role="status">{result}</small> : null}
          </>
        )}
      </footer>
    </section>
  );
}

/**
 * 한 편 보내기. 강의 패널의 `start("shared", true)`와 같은 자료·프롬프트다.
 *
 * 보내기 직전에 상세를 다시 읽는다 — 목록을 연 뒤 다른 관리자가 그 편의 링크를 만들었으면 덮지 않는다.
 * 다시 만들기(`remake`)는 덮는 것이 목적이므로 이 검사를 건너뛰고, 보내기 직전 링크를 `remember`에 넘긴다.
 */
async function sendOne(target: BlockPreviewTarget, template: string,
  remember: (before: string) => void): Promise<SendOutcome> {
  const base = lectureBase(target.subject, target.runId);
  const detail = await api<LectureDetail>(base);
  const remake = target.status === "remake";
  if (!remake && detail.preview?.shareUrl) return { kind: "skipped", reason: "그새 링크가 생겼습니다" };
  if (!detail.files.some((file) => file.kind === "notes_prev")) return { kind: "skipped", reason: "작년 필기가 없습니다" };
  if (detail.previewSource?.attachmentNeedsReview) return { kind: "skipped", reason: "예습 필기가 아직 준비되지 않았습니다" };
  notePreviewAction(base, "screate");
  const files = await previewFiles(base, detail);
  await requestPreview({
    requestId: `${target.runId}-block-${performance.now()}`,
    lectureId: `${target.subject}/${target.runId}`,
    provider: "chatgpt",
    mode: "shared",
    prompt: renderPreviewPrompt(template, detail),
    files,
    autoSend: true,
    background: true,
  });
  if (remake) remember(detail.preview?.shareUrl ?? "");
  return { kind: "sent" };
}

function sendable(status: BlockPreviewTarget["status"]) {
  return status === "make" || status === "remake";
}

/** 체크할 수 있나. 새로 만들 편은 그새 링크가 저장되면 끝난 것이다. 다시 만들 편은 원래 링크가 있다. */
function canPick(target: BlockPreviewTarget, linkedNow: Set<string>) {
  if (target.status === "remake") return true;
  return target.status === "make" && !linkedNow.has(key(target));
}

function key(lecture: { subject: string; runId: string }) {
  return `${lecture.subject}/${lecture.runId}`;
}

function shortDate(date: string) {
  const [, month, day] = date.split("-");
  return `${Number(month)}.${Number(day)}`;
}

function rowTone(target: BlockPreviewTarget, row: RowState | undefined, done: boolean) {
  if (done) return "done";
  if (row?.phase === "failed") return "failed";
  if (row?.phase === "sending" || row?.phase === "sent") return "active";
  return sendable(target.status) ? "todo" : "muted";
}

function rowLabel(target: BlockPreviewTarget, row: RowState | undefined, done: boolean, checked: boolean) {
  const remake = target.status === "remake";
  if (done) return remake ? "새 링크 저장됨" : "링크 저장됨";
  switch (row?.phase) {
    case "sending": return "보내는 중…";
    case "sent": return remake ? "보냄 · 새 링크 기다리는 중" : "보냄 · 링크 기다리는 중";
    case "skipped": return `건너뜀 · ${row.reason}`;
    case "failed": return `실패 · ${row.reason}`;
    default:
      if (target.status === "no-notes") return "작년 필기 없음";
      if (target.status === "linked") return "링크 있음 · 작년 필기 없음";
      if (remake) return checked ? "링크 있음 · 다시 만들기" : "링크 있음 · 그대로 둠";
      return "만들 것";
  }
}
