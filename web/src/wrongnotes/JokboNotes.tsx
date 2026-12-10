import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { MemoBox } from "../bank/MineQuestionDialog";
import { JOKBO_MIX_PATH, JOKBO_STARRED_HREF } from "../bank/mixLinks";
import { JokboBody } from "../jokbo/JokboBody";
import { FigureProvider, useFreshFigures } from "../jokbo/figures";
import { memoPathOf, putStar, StarButton } from "../jokbo/itemNotes";
import { fixPathOf } from "../jokbo/JokboFix";
import { postAnswer, putBand, shownBand } from "../jokbo/marks";
import { grade, needed, type Verdict } from "../jokbo/selection";
import { keyToken, matchAction } from "../shortcuts/catalog";
import { useShortcuts } from "../shortcuts/store";
import type { JokboItemNote, JokboNoteEntry, JokboNotes as JokboNotesData } from "../types/jokbo";
import { useFlagPreference } from "../preferences";
import { Group, LecturePicker, RemoveButton, ShowAllButton, SolveLink, STAR_ONLY, StarOnlyToggle, useHovered, useRemoveConfirm, type PickLecture } from "./parts";

/**
 * 오답노트 족보 탭(docs/changes/2026-12-08-wrong-notes-redesign).
 *
 * 담긴 것: 족보 퀴즈에서 틀린 문제와 전에 모르겠음·주의로 넣은 문제 — 구분 없이 한 목록이다(사용자 12-08).
 * 카드 오른쪽 위에 별표와 X. X는 오답노트에서 뺀다(저장 값은 예전 그대로 band=null). 뺀 줄은 그 자리에 한 줄로 남아
 * 「다시 담기」로 되돌릴 수 있고, 다음에 들어오면 없다.
 * 목록은 들어올 때 한 번 세운다. 카드는 답을 가린 채 시작하고, 선지를 고르면 채점한다(기록은 족보 풀이와 같다).
 */
export function lectureLabel(e: JokboNoteEntry): string {
  const title = e.lecture.title.replace(/^[^)\s]{1,8}\)\s*/, "");
  return /^\d+$/.test(e.lecture.number) ? `${e.lecture.number}. ${title}` : title;
}

/** 이 탭에 실리는 줄(표시가 붙은 것). 화면 머리의 수도 이것을 센다. */
export function keptEntries(data: JokboNotesData | null): JokboNoteEntry[] {
  return (data?.items ?? []).filter(e => shownBand(e.mark.band) !== null);
}

/**
 * `path`·`events`는 고른 블럭(2026-12-08-wrongnote-block): `path`는 이 목록을 받은 주소(그림 주소 갱신에 다시 쓴다),
 * `events`는 블럭의 칸(별표 수·별표 모아풀기를 이 블럭으로 좁힌다). `events`가 없으면 전부다.
 */
export function JokboNotes({ data, path, events, switcher, picker }: {
  data: JokboNotesData; path: string | null; events: string[] | null; switcher: ReactNode; picker: ReactNode;
}) {
  const entries = useMemo(() => keptEntries(data), [data]);
  const [gone, setGone] = useState<ReadonlySet<string>>(new Set());
  const [stars, setStars] = useState<Record<string, boolean>>(() => Object.fromEntries(data.items.map(e => [e.item.id, e.starred])));
  const [memos, setMemos] = useState<Record<string, string>>(() => Object.fromEntries(data.items.map(e => [e.item.id, e.memo])));
  // 이 블럭의 별표 문항 중 오답노트에 없는 것. 못 읽으면 이 화면의 별표만 센다.
  const [elsewhere, setElsewhere] = useState<JokboItemNote[]>([]);
  const [off, setOff] = useState<ReadonlySet<string>>(new Set());
  const [starOnly, setStarOnly] = useFlagPreference(STAR_ONLY);
  const [showAll, setShowAll] = useState(false);
  const queue = useRef<Record<string, Promise<unknown>>>({});
  const confirm = useRemoveConfirm();
  const { hovered, bind } = useHovered();
  // 그림 서명 주소가 만료되면(오래 열어 둔 오답노트) 목록을 다시 받아 새 주소로(2026-12-01-jokbo-resume).
  const figures = useFreshFigures(useCallback(
    () => path ? api<JokboNotesData>(path).then(got => got.items.map(e => e.item)) : Promise.resolve([]), [path]));

  useEffect(() => {
    let alive = true;
    const here = new Set(data.items.flatMap(e => [e.item.id, ...(e.item.mergedFrom ?? []).map(m => m.id)]));
    api<{ notes: JokboItemNote[] }>("/api/jokbo/notes?starred=true")
      .then(mine => {
        const inBlock = events ? new Set(events) : null;
        if (alive) setElsewhere(mine.notes.filter(n => !here.has(n.itemId) && (!inBlock || inBlock.has(n.eventId))));
      })
      .catch(() => { /* 수를 못 읽어도 화면은 그대로 */ });
    return () => { alive = false; };
  }, [data, events]);

  const lectures = useMemo(() => {
    const out = new Map<string, PickLecture & { date: string }>();
    for (const e of entries) {
      const got = out.get(e.lecture.eventId);
      if (got) got.count += 1;
      else out.set(e.lecture.eventId, { id: e.lecture.eventId, label: lectureLabel(e), date: e.lecture.date, count: 1 });
    }
    return [...out.values()].sort((a, b) => a.date.localeCompare(b.date) || a.label.localeCompare(b.label, "ko"));
  }, [entries]);

  /** 같은 문항의 쓰기는 누른 순서대로 간다. 실패는 화면을 막지 않고 다음에 들어오면 서버 값이다. */
  const write = (id: string, step: () => Promise<unknown>) => {
    queue.current[id] = (queue.current[id] ?? Promise.resolve()).then(step).catch(() => undefined);
  };
  const toggleStar = (e: JokboNoteEntry) => {
    const next = !stars[e.item.id];
    setStars(prev => ({ ...prev, [e.item.id]: next }));
    write(e.item.id, () => putStar(e.lecture.eventId, e.item.id, next));
  };
  const remove = (e: JokboNoteEntry) => confirm.ask(() => {
    setGone(prev => new Set(prev).add(e.item.id));
    write(e.item.id, () => putBand(e.lecture.eventId, e.item.id, null));
  });
  const restore = (e: JokboNoteEntry) => {
    setGone(prev => { const next = new Set(prev); next.delete(e.item.id); return next; });
    write(e.item.id, () => putBand(e.lecture.eventId, e.item.id, e.mark.band));
  };
  const answered = (e: JokboNoteEntry, verdict: Verdict) => write(e.item.id, () => postAnswer(e.lecture.eventId, e.item.id, verdict));

  // 별표 단축키(풀이 화면과 같은 설정): 마우스가 올라간 카드에 붙는다.
  const { bindings } = useShortcuts();
  const live = useRef({ entries, gone, toggleStar });
  live.current = { entries, gone, toggleStar };
  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.repeat || event.isComposing || !hovered.current) return;
      if (event.target instanceof HTMLElement
        && event.target.closest("input, textarea, select, [contenteditable]:not([contenteditable='false'])")) return;
      if (document.querySelector("dialog[open], [role='dialog'][aria-modal='true']")) return;
      if (matchAction(bindings, "jokbo", "front", keyToken(event)) !== "jokbo.star") return;
      const entry = live.current.entries.find(e => e.item.id === hovered.current);
      if (!entry || live.current.gone.has(entry.item.id)) return;
      event.preventDefault();
      live.current.toggleStar(entry);
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [bindings, hovered]);

  const inLecture = entries.filter(e => !off.has(e.lecture.eventId));
  const shown = inLecture.filter(e => !starOnly || stars[e.item.id]);
  const left = shown.filter(e => !gone.has(e.item.id));
  const solve = useMemo(() => {
    // 보이는 강의(이 블럭에서 켠 것)를 늘 넘긴다 — 시작 화면도 그 칸만 읽는다.
    const params = new URLSearchParams({ wrong: "1" });
    for (const l of lectures) if (!off.has(l.id)) params.append("e", l.id);
    return `${JOKBO_MIX_PATH}?${params.toString()}`; // 별표만은 계정 설정이라 시작 화면이 같은 값을 읽는다
  }, [off, lectures]);
  const starredHere = data.items.filter(e => stars[e.item.id]);
  const starCount = elsewhere.length + starredHere.length;
  // 별표 모아풀기: 블럭을 고른 화면이면 이 블럭 칸의 별표만(강의 거르기와는 상관없다).
  const starHref = events
    ? `${JOKBO_STARRED_HREF}&${new URLSearchParams([...new Set([...elsewhere.map(n => n.eventId), ...starredHere.map(e => e.lecture.eventId)])].map(id => ["e", id]))}`
    : JOKBO_STARRED_HREF;

  let index = 0;
  return (
    <FigureProvider value={figures}>
      <header className="page-head mq-head wn-head">
        <div className="wn-title"><h1>오답노트</h1>{picker}</div>
        <div className="wn-head-actions">
          {starCount ? <Link className="pill-button jokbo-star-link" to={starHref}>
            <span aria-hidden="true">★</span> 별표 모아풀기 <b>{starCount}</b></Link> : null}
          <SolveLink to={solve} count={left.length} />
        </div>
      </header>
      {switcher}
      {entries.length ? (
        <div className="wn-bar">
          <LecturePicker lectures={lectures} off={off} onChange={setOff} />
          <StarOnlyToggle on={starOnly} count={inLecture.filter(e => stars[e.item.id]).length} onChange={setStarOnly} />
          <ShowAllButton on={showAll} onToggle={() => setShowAll(v => !v)} />
        </div>
      ) : null}

      {lectures.map(l => {
        const rows = shown.filter(e => e.lecture.eventId === l.id);
        if (!rows.length) return null;
        const first = index;
        index += rows.length;
        return (
          <Group key={l.id} label={l.label} count={rows.length}>
            {rows.map((e, i) => (
              <JokboCard key={e.item.id} entry={e} index={first + i + 1} open={showAll} hover={bind(e.item.id)}
                removed={gone.has(e.item.id)} onRemove={() => remove(e)} onRestore={() => restore(e)}
                starred={Boolean(stars[e.item.id])} onStar={() => toggleStar(e)} starKeys={bindings["jokbo.star"]}
                memo={memos[e.item.id] ?? ""} onMemo={text => setMemos(prev => ({ ...prev, [e.item.id]: text }))}
                onAnswered={v => answered(e, v)} />
            ))}
          </Group>
        );
      })}
      {entries.length ? null : <p className="wn-note-line">비어 있음</p>}
      {data.missing ? <p className="wn-note-line">볼 수 없는 문제 {data.missing}</p> : null}
      {confirm.dialog}
    </FigureProvider>
  );
}

function JokboCard({ entry, index, open, hover, removed, onRemove, onRestore, starred, onStar, starKeys, memo, onMemo, onAnswered }: {
  entry: JokboNoteEntry; index: number; open: boolean;
  hover: { onMouseEnter: () => void; onMouseLeave: () => void };
  removed: boolean; onRemove: () => void; onRestore: () => void;
  starred: boolean; onStar: () => void; starKeys?: readonly string[];
  memo: string; onMemo: (text: string) => void;
  onAnswered: (verdict: Verdict) => void;
}) {
  const item = entry.item;
  const [picked, setPicked] = useState<number[]>([]);
  const [verdict, setVerdict] = useState<Verdict | null>(null);
  const [memoError, setMemoError] = useState("");
  const revealed = open || verdict !== null;
  const need = needed(item);
  const years = item.years?.length ? item.years : [item.yearLabel];

  function check(choice: number[]) {
    if (verdict !== null) return;
    const v: Verdict = choice.length ? grade(item, choice) : "ungraded";
    setPicked(choice);
    setVerdict(v);
    if (choice.length) onAnswered(v);
  }
  function pick(n: number) {
    if (revealed) return;
    if (need === 1) { check([n]); return; }
    setPicked(prev => (prev.includes(n) ? prev.filter(c => c !== n) : [...prev, n]));
  }

  return (
    <li className={`quiz-card bank-card jokbo-card jokbo-note${removed ? " is-gone" : starred ? " is-starred" : ""}`} {...hover}>
      <div className="jokbo-meta">
        <span className="jokbo-note-index">{index}</span>
        <span className={`jokbo-who is-${entry.kind}`}>{years.join("·")} {entry.professors.join(", ") || "교수 미상"}</span>
        <span className="jokbo-num">{item.number}번</span>
        {entry.mark.wrongCount ? <span className="jokbo-note-wrong">틀림 {entry.mark.wrongCount}</span> : null}
        {removed ? null : <StarButton on={starred} onToggle={onStar} keys={starKeys} />}
        <RemoveButton removed={removed} onRemove={onRemove} onRestore={onRestore} />
      </div>
      {removed ? <p className="wn-gone-stem">{item.stem}</p> : <>
        {/* 고르지 않고 「정답 보기」로 연 것은 판정이 없다. */}
        <JokboBody item={item} picked={picked} revealed={revealed} verdict={picked.length ? verdict : null}
          onPick={revealed ? undefined : pick} fixPath={fixPathOf(memoPathOf(entry.lecture.eventId, item.id))} />
        {revealed ? null : (
          <div className="wn-foot">
            {need > 1 ? (
              <button type="button" className="quiz-submit" disabled={picked.length !== need} onClick={() => check(picked)}>확인 · {need}개</button>
            ) : null}
            <button type="button" className="pill-button" onClick={() => check([])}>정답 보기</button>
          </div>
        )}
        {revealed ? <MemoBox value={memo} path={memoPathOf(entry.lecture.eventId, item.id)} disabled={false}
          onEditing={() => setMemoError("")} onSaved={onMemo} onError={setMemoError} /> : null}
        {revealed && memoError ? <p className="notice is-error" role="alert">{memoError}</p> : null}
      </>}
    </li>
  );
}
