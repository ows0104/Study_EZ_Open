import { useEffect, useImperativeHandle, useRef, useState, type Ref } from "react";
import { createPortal } from "react-dom";
import { api } from "../api";
import { ariaKeys } from "../shortcuts/catalog";
import { Keys } from "../shortcuts/ShortcutDialog";
import { MemoText } from "./MemoText";

/** Main-Quiz 내 문제(2026-11-15, docs/changes/2026-11-15-root-personal-questions).
 * new: 지금 문항 자리에 빈 새 문제 · copy: 지금 문항을 내게 보이는 그대로 채워 새 문제 · edit: 내 문제 고치기. */
export type MineMode = "new" | "copy" | "edit";
type Draft = { question: string; answer: string; explanation: string; mine: boolean; enabled: boolean };
const TITLE: Record<MineMode, string> = { new: "이 자리에 새 문제", copy: "복사해서 고치기", edit: "내 문제 고치기" };

export function MineQuestionDialog({ base, mode, questionId, onClose, onSaved }: {
  /** `/api/root-learning/lectures/{subject}/{run_id}` */
  base: string; mode: MineMode; questionId: string; onClose: () => void; onSaved: (note: string) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [ready, setReady] = useState(mode === "new");
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState("");
  const [explanation, setExplanation] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => { dialog.current?.showModal(); }, []);
  useEffect(() => {
    if (mode === "new") return;
    let live = true;
    api<Draft>(`${base}/questions/${encodeURIComponent(questionId)}/mine-draft`).then(draft => {
      if (!live) return;
      setQuestion(draft.question); setAnswer(draft.answer); setExplanation(draft.explanation); setReady(true);
    }).catch(cause => { if (live) setError((cause as Error).message); });
    return () => { live = false; };
  }, [base, mode, questionId]);
  useEffect(() => { if (ready) dialog.current?.querySelector("textarea")?.focus(); }, [ready]);
  async function save() {
    if (busy || !ready) return;
    setBusy(true); setError("");
    const body = { requestId: crypto.randomUUID(), question, answer, explanation };
    try {
      if (mode === "edit") {
        await api(`${base}/mine/${encodeURIComponent(questionId)}`, { method: "PUT", body: JSON.stringify({ ...body, action: "save" }) });
        onSaved("내 문제를 고쳤습니다.");
      } else {
        await api(`${base}/mine`, { method: "POST", body: JSON.stringify({ ...body, anchorQuestionId: questionId, copy: mode === "copy" }) });
        onSaved("내 문제를 만들었습니다. 이 문항 옆에서 복습 일정을 받고, 학습률에는 들어가지 않습니다.");
      }
    } catch (cause) { setError((cause as Error).message); }
    finally { setBusy(false); }
  }
  return createPortal(<dialog ref={dialog} className="bank-feedback-dialog mq-mine-dialog" aria-labelledby="mq-mine-title"
    onCancel={event => { event.preventDefault(); if (!busy) onClose(); }}>
    <form onSubmit={event => { event.preventDefault(); void save(); }}>
      <header><h2 id="mq-mine-title">{TITLE[mode]}</h2>
        <button type="button" className="is-quiet" aria-label="창 닫기" disabled={busy} onClick={onClose}>×</button></header>
      <p className="bank-personal-hint">내 계정에만 보이는 문제입니다. 원래 문항과 학습 기록은 바뀌지 않습니다.
        {mode !== "edit" ? " 이 문항 옆에서 복습 일정을 받고, 학습률·카드 수에는 들어가지 않습니다." : ""}</p>
      {!ready && !error ? <p role="status">문항을 불러오는 중…</p> : null}
      {ready ? <>
        <label>발문<textarea disabled={busy} required rows={4} maxLength={4000} value={question} onChange={e => setQuestion(e.target.value)} /></label>
        <label>정답<textarea disabled={busy} required rows={3} maxLength={4000} value={answer} onChange={e => setAnswer(e.target.value)} /></label>
        <label>해설 (선택)<textarea disabled={busy} rows={3} maxLength={4000} value={explanation} onChange={e => setExplanation(e.target.value)} /></label>
      </> : null}
      {error ? <p className="notice is-error" role="alert">{error}</p> : null}
      <footer>
        <button type="button" className="is-quiet" disabled={busy} onClick={onClose}>취소</button>
        {ready ? <button type="submit" disabled={busy || !question.trim() || !answer.trim()}>{busy ? "저장하는 중…" : "저장"}</button> : null}
      </footer>
    </form>
  </dialog>, document.body);
}

/** 바깥(풀이 화면의 단축키)에서 메모 입력을 연다. */
export type MemoHandle = { edit: () => void };

/**
 * 답을 연 뒤 뒷면의 「내 메모」. 나만 본다. 입력하는 동안 풀이 단축키는 textarea라 동작하지 않는다.
 * 해설 상자와 같은 틀에 마크다운으로 그린다(MemoText.tsx). 빈 메모는 가운데 「메모 쓰기」 단추 하나다
 * (docs/changes/2026-12-09-quiz-memo). `keys`는 그 화면에서 메모를 여는 단축키(기본 M) — 듣는 것은 풀이 화면이다.
 */
export function MemoBox({ value, path, disabled, onEditing, onSaved, onError, keys, handle }: {
  value: string; path: string; disabled: boolean; onEditing: (on: boolean) => void;
  onSaved: (memo: string) => void; onError: (message: string) => void;
  keys?: readonly string[]; handle?: Ref<MemoHandle>;
}) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState(value);
  const [busy, setBusy] = useState(false);
  const area = useRef<HTMLTextAreaElement>(null);
  useEffect(() => {
    if (!open) return;
    const node = area.current;
    node?.focus();
    node?.setSelectionRange(node.value.length, node.value.length);
  }, [open]);
  function edit(on: boolean) { setOpen(on); setText(value); onEditing(on); }
  useImperativeHandle(handle, () => ({ edit() { if (!disabled && !open) edit(true); } }));
  async function save() {
    if (busy) return;
    setBusy(true);
    try {
      const got = await api<{ memo: string }>(path, { method: "PUT", body: JSON.stringify({ requestId: crypto.randomUUID(), text }) });
      onSaved(got.memo); setOpen(false); onEditing(false);
    } catch (cause) { onError((cause as Error).message); }
    finally { setBusy(false); }
  }
  if (!open && !value) return <div className="mq-memo is-empty">
    <button type="button" className="is-quiet" disabled={disabled} aria-keyshortcuts={ariaKeys(keys)} onClick={() => edit(true)}>메모 쓰기 <Keys keys={keys} /></button>
  </div>;
  return <section className={`mq-memo${open ? " is-editing" : ""}`}>
    <header className="mq-memo-head">
      <h2>내 메모</h2>
      {open ? null : <button type="button" className="is-quiet mq-memo-edit" disabled={disabled} aria-keyshortcuts={ariaKeys(keys)}
        onClick={() => edit(true)}>고치기 <Keys keys={keys} /></button>}
    </header>
    {open ? <>
      <textarea ref={area} aria-label="내 메모" rows={Math.min(16, Math.max(3, text.split(/\n/).length + 1))} maxLength={2000} disabled={busy} value={text}
        onChange={e => setText(e.target.value)}
        onKeyDown={e => {
          if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); void save(); }
          if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); edit(false); }
        }} />
      <div className="mq-memo-actions">
        <button type="button" className="is-quiet" disabled={busy} onClick={() => edit(false)}>취소</button>
        <button type="button" disabled={busy} onClick={() => void save()}>{busy ? "저장하는 중…" : "저장"} <kbd>Ctrl+Enter</kbd></button>
      </div>
    </> : <MemoText text={value} className="mq-memo-text" />}
  </section>;
}
