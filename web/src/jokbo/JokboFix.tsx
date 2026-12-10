import { useState, useSyncExternalStore } from "react";
import { api } from "../api";
import type { JokboItem } from "../types/jokbo";

/**
 * 족보 문항 사이트 교정(docs/changes/2026-12-10-jokbo-site-fix, 사용자 「족보 답, 발문 수정 기능이 필요해」).
 *
 * 관리자만 본다. 답을 본 뒤 「문항 수정」으로 발문·선지·답·해설을 고치면 서버가 교정을 족보 문서 위에 얹어 모두에게 내준다
 * (문서 자체와 러너의 로컬 교정은 그대로). 폼은 지금 값 전부를 보내고 서버가 원래 문항과 다른 칸만 남긴다.
 *
 * 고친 문항은 이 화면에 바로 보인다. 다만 이미 연 판의 채점은 불러온 때의 답을 쓰므로, 새 답으로 채점되는 것은 다음에 열 때부터다.
 */

/** 메모 주소(`/api/jokbo/events/<칸>/items/<문항>/memo`)에서 교정 주소를 얻는다 — 풀이 화면이 문항의 칸을 아는 길이 그 주소다. */
export const fixPathOf = (memoPath: string) => memoPath.replace("/api/jokbo/", "/api/admin/jokbo/").replace(/\/memo$/, "/fix");

// 방금 고친 문항. 풀이 카드는 문제·답 묶음이 따로 그려지므로 둘이 같이 보도록 화면 밖에 둔다. 새로 불러오면 서버 값이 온다.
const fixed = new Map<string, JokboItem>();
const listeners = new Set<() => void>();
function subscribe(fn: () => void) { listeners.add(fn); return () => { listeners.delete(fn); }; }
function setFixed(path: string, item: JokboItem) { fixed.set(path, item); listeners.forEach(fn => fn()); }

/** 이 화면에서 방금 고쳤으면 고친 문항, 아니면 받은 그대로. */
export function useFixedItem(path: string | undefined, item: JokboItem): JokboItem {
  const got = useSyncExternalStore(subscribe, () => (path ? fixed.get(path) : undefined));
  return got ?? item;
}

type FixResponse = { item: JokboItem; clearedMarks?: number };

/** 서버 문항에는 화면의 열쇠(모아풀기 `<칸>~<ID>`)와 그림 주소가 없다. 보이던 것의 것을 그대로 쓴다. */
function shownAs(got: JokboItem, shown: JokboItem): JokboItem {
  return { ...got, id: shown.id, variantGroup: shown.variantGroup, figures: shown.figures };
}

const same = (a: number[], b: number[]) => a.length === b.length && a.every((n, i) => n === b[i]);

export function JokboFixForm({ item, path, onClose }: { item: JokboItem; path: string; onClose: () => void }) {
  const x = item.explanation;
  const [note, setNote] = useState("");
  const [shared, setShared] = useState(item.sharedPrompt ?? "");
  const [stem, setStem] = useState(item.stem);
  const [choices, setChoices] = useState(item.choices);
  const [answers, setAnswers] = useState(item.answers);
  const [mode, setMode] = useState(item.answerMode);
  const [allCorrect, setAllCorrect] = useState(item.allCorrect || item.answerStatus === "all-correct");
  const [text, setText] = useState(x?.text ?? "");
  const [choiceNotes, setChoiceNotes] = useState(() => item.choices.map((_, i) => x?.choiceNotes?.[i] ?? ""));
  const [caution, setCaution] = useState(x?.caution ?? "");
  const keyChanged = !same(answers, item.answers) || allCorrect !== (item.allCorrect || item.answerStatus === "all-correct");
  const [reset, setReset] = useState<boolean | null>(null);   // null: 아직 안 건드림 — 답을 바꾸면 켜진 것으로 본다
  const resetMarks = reset ?? keyChanged;
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  function toggle(n: number) {
    setAnswers(prev => (prev.includes(n) ? prev.filter(a => a !== n) : [...prev, n].sort((a, b) => a - b)));
  }
  const at = <T,>(list: T[], i: number, value: T) => list.map((v, k) => (k === i ? value : v));

  async function send(method: "PUT" | "DELETE") {
    if (busy) return;
    setBusy(true); setError("");
    try {
      const body = method === "DELETE" ? undefined : JSON.stringify({
        note, stem, choices, answers: allCorrect ? [] : answers, answerMode: mode, allCorrect,
        ...(item.sharedPrompt !== undefined || shared ? { sharedPrompt: shared } : {}),
        ...(x || text.trim() ? { explanation: { text, caution, ...(choices.length ? { choiceNotes } : {}) } } : {}),
        resetMarks,
      });
      const got = await api<FixResponse>(path, { method, body });
      setFixed(path, shownAs(got.item, item));
      onClose();
    } catch (cause) { setError((cause as Error).message); }
    finally { setBusy(false); }
  }

  return (
    // 풀이 화면의 단축키(숫자·스페이스·Z)가 입력을 가로채지 않게 한다.
    <section className="jokbo-fix" aria-label="문항 수정" onKeyDown={e => e.stopPropagation()}>
      <h2>문항 수정 <small>관리자 · 모든 학생에게 반영</small></h2>
      {item.sharedPrompt !== undefined ? (
        <label>공통 지문<textarea rows={4} value={shared} disabled={busy} onChange={e => setShared(e.target.value)} /></label>
      ) : null}
      <label>발문<textarea rows={Math.min(14, Math.max(3, Math.ceil(stem.length / 60) + 1))} value={stem} disabled={busy} onChange={e => setStem(e.target.value)} /></label>
      {choices.length ? (
        <fieldset disabled={busy}>
          <legend>선지 · 정답 표시 · 선지별 해설</legend>
          {choices.map((choice, i) => (
            <div key={i} className="jokbo-fix-choice">
              <label className="jokbo-fix-key" title="정답">
                <input type="checkbox" checked={!allCorrect && answers.includes(i + 1)} disabled={allCorrect} onChange={() => toggle(i + 1)} />
                <b>{i + 1}</b>
              </label>
              <div>
                <input type="text" aria-label={`선지 ${i + 1}`} value={choice} onChange={e => setChoices(at(choices, i, e.target.value))} />
                <textarea rows={2} aria-label={`선지 ${i + 1} 해설`} placeholder="선지별 해설" value={choiceNotes[i] ?? ""}
                  onChange={e => setChoiceNotes(at(choiceNotes, i, e.target.value))} />
              </div>
            </div>
          ))}
          <div className="jokbo-fix-row">
            <label><input type="checkbox" checked={allCorrect} onChange={e => setAllCorrect(e.target.checked)} /> 전원 정답</label>
            {!allCorrect && answers.length > 1 ? (
              <label>정답이 여럿일 때
                <select value={mode} onChange={e => setMode(e.target.value as JokboItem["answerMode"])}>
                  <option value="one_of">아무거나 맞으면 정답</option>
                  <option value="all_of">모두 골라야 정답</option>
                </select>
              </label>
            ) : null}
            {!allCorrect && !answers.length ? <span className="jokbo-fix-hint">정답 표시가 없으면 채점하지 않습니다.</span> : null}
          </div>
        </fieldset>
      ) : null}
      <label>해설<textarea rows={5} value={text} disabled={busy} onChange={e => setText(e.target.value)} /></label>
      <label>주의 문구 <small>비우면 안 보입니다</small><textarea rows={2} value={caution} disabled={busy} onChange={e => setCaution(e.target.value)} /></label>
      <label>고친 사유 <small>학생에게 「교정: …」으로 보입니다</small>
        <input type="text" maxLength={500} value={note} disabled={busy} placeholder="예: 답안지 오기 — 처치 배정이 없는 관찰연구" onChange={e => setNote(e.target.value)} />
      </label>
      <label className="jokbo-fix-reset">
        <input type="checkbox" checked={resetMarks} disabled={busy} onChange={e => setReset(e.target.checked)} />
        이 문항의 풀이 기록 지우기 <small>모든 학생의 맞음·틀림 횟수와 오답노트 표시. 메모·별표는 남습니다. 되돌릴 수 없습니다.</small>
      </label>
      {error ? <p className="notice is-error" role="alert">{error}</p> : null}
      <div className="jokbo-fix-actions">
        {item.siteFixed ? <button type="button" className="is-quiet" disabled={busy} onClick={() => void send("DELETE")}>교정 되돌리기</button> : null}
        <button type="button" className="is-quiet" disabled={busy} onClick={onClose}>취소</button>
        <button type="button" disabled={busy || !note.trim()} onClick={() => void send("PUT")}>{busy ? "저장하는 중…" : "저장"}</button>
      </div>
    </section>
  );
}
