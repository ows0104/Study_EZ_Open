import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useFlagPreference } from "../preferences";
import { Toggle } from "../Toggle";
import { STAR_ONLY } from "../wrongnotes/parts";
import { api, ApiError } from "../api";
import { Icon } from "../shell/icons";
import type { JokboItem, JokboItemNote, JokboMark, JokboNotes, JokboResponse } from "../types/jokbo";
import { jokboMixHref, readJokboMix } from "../bank/mixLinks";
import { useNoteLecture } from "../notes/noteLecture";
import { noteKeys, useItemNotes } from "./itemNotes";
import { shownBand, useMarkWriter } from "./marks";
import { JokboSolve, lectureTitle, ResumeButton, type RunProgress } from "./JokboPage";
import { useRunHistory } from "./runHistory";
import { useJokboScope } from "./scopePref";
import { FigureProvider, useFreshFigures } from "./figures";
import { dropRun, MIX_RUN, readRun, RUN_STATE, restoreRun, runPosition, sameEvents, saveRun, STAR_RUN, syncRun, toSaved, WRONG_RUN, type Restored } from "./resume";
import "./runSync";
import { professorsOf, type JokboScope } from "./selection";
import { canSame, laneItems, mixKey, shuffle, splitKey, spread, tagItems, type MixOrder } from "./mixOrder";
import "../bank/main-quiz.css";
import "../bank/root-batch.css";
import "../lecture/prequiz.css";
import "./jokbo.css";

/**
 * 족보 모아풀기(docs/changes/2026-11-18-jokbo-mix, 사용자 「모든 족보를 묶어서 푸는 기능」).
 *
 * 시작 화면: 같은 교수만/다른 교수까지(전체 + 강의별), 모아풀기(강의 수에 맞춰 고르게 배분)/섞어풀기.
 * 풀이·끝 화면은 강의 하나 족보(`JokboSolve`)를 그대로 쓴다. 채점·오답노트 표시·회독은 그 문항의 시간표 칸으로 간다.
 *
 * 이어풀기(2026-12-01-jokbo-resume): 끝나지 않은 판 하나를 고른 강의 조합과 무관하게 저장한다(`MIX_RUN`).
 * 새 판은 첫 답을 고를 때 이전 판을 대신한다. 조합이 다른 화면의 「이어풀기」는 저장된 조합의 주소로 옮겨 간다.
 *
 * 별표만 모아풀기(2026-12-03-jokbo-memo-star, `?starred=1`): 강의를 고르지 않는다. 별표가 붙은 문항의 강의를 모두 받아
 * 별표 문항만 낸다(교수 범위는 고르지 않는다). 판은 강의 모아풀기와 따로 저장하고(`STAR_RUN`), 회독으로 세지 않는다.
 *
 * 오답 풀기(2026-12-08-wrong-notes-redesign, `?wrong=1`): 오답노트의 「퀴즈로 풀기」가 연다. 오답노트에 있는 문항만 내고,
 * 오답노트에서 고른 강의(`e=`)가 넘어오고, 「별표만」은 오답노트와 같은 계정 설정이다. 교수 범위·강의별·순서는 보통 모아풀기처럼 고른다.
 * 판은 따로 저장하고(`WRONG_RUN`) 회독으로 세지 않는다.
 */

type Lane = { eventId: string; data?: JokboResponse; error?: string };

export function JokboMixPage() {
  const [search] = useSearchParams();
  const eventIds = useMemo(() => readJokboMix(search), [search]);
  if (search.get("wrong") === "1") return <WrongMix eventIds={eventIds} />;
  if (search.get("starred") === "1") return <StarredMix eventIds={eventIds} />;
  return <Mix key={eventIds.join(",")} eventIds={eventIds} />;
}

/** 별표 문항을 읽어 그 강의들로 모아풀기를 연다. `wanted`(오답노트에서 고른 블럭의 칸)가 있으면 그 칸만. */
function StarredMix({ eventIds: wanted }: { eventIds: string[] }) {
  const [starred, setStarred] = useState<JokboItemNote[] | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let alive = true;
    api<{ notes: JokboItemNote[] }>("/api/jokbo/notes?starred=true")
      .then(got => { if (alive) setStarred(got.notes); })
      .catch((cause: unknown) => { if (alive) setError((cause as Error).message); });
    return () => { alive = false; };
  }, []);
  const kept = useMemo(() => (starred ?? []).filter(n => !wanted.length || wanted.includes(n.eventId)), [starred, wanted]);
  const eventIds = useMemo(() => [...new Set(kept.map(n => n.eventId))], [kept]);
  const only = useMemo(() => new Set(kept.map(n => mixKey(n.eventId, n.itemId))), [kept]);
  if (error) return <main className="main-quiz-learning jokbo-learning"><p className="notice is-error">{error}</p></main>;
  if (!starred) return <main className="main-quiz-learning jokbo-learning"><p className="event-panel-loading">불러오는 중…</p></main>;
  return <Mix eventIds={eventIds} only={only} />;
}

/** 오답노트 문항을 읽어 그 강의들로 연다. `wanted`가 있으면 그 강의만. */
function WrongMix({ eventIds: wanted }: { eventIds: string[] }) {
  const [entries, setEntries] = useState<JokboNotes["items"] | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let alive = true;
    // 고른 강의가 있으면 그 칸만 서버에 묻는다(2026-12-08-wrongnote-block).
    const query = wanted.length ? `?${new URLSearchParams(wanted.map(id => ["event", id]))}` : "";
    api<JokboNotes>(`/api/jokbo/wrong-notes${query}`)
      .then(got => { if (alive) setEntries(got.items.filter(e => shownBand(e.mark.band) !== null)); })
      .catch((cause: unknown) => { if (alive) setError((cause as Error).message); });
    return () => { alive = false; };
  }, [wanted]);
  const kept = useMemo(() => (entries ?? []).filter(e => !wanted.length || wanted.includes(e.lecture.eventId)), [entries, wanted]);
  const eventIds = useMemo(() => [...new Set(kept.map(e => e.lecture.eventId))], [kept]);
  const only = useMemo(() => new Set(kept.map(e => mixKey(e.lecture.eventId, e.item.id))), [kept]);
  if (error) return <main className="main-quiz-learning jokbo-learning"><p className="notice is-error">{error}</p></main>;
  if (!entries) return <main className="main-quiz-learning jokbo-learning"><p className="event-panel-loading">불러오는 중…</p></main>;
  return <Mix key={eventIds.join(",")} eventIds={eventIds} only={only} wrong />;
}

function Mix({ eventIds, only, wrong = false }: {
  eventIds: string[]; only?: Set<string>;
  /** 오답 풀기: `only`가 오답노트 문항이고, 교수 범위·별표만을 그 안에서 고른다. */
  wrong?: boolean;
}) {
  const runKey = wrong ? WRONG_RUN : only ? STAR_RUN : MIX_RUN;
  const [starPref, setStarsOnly] = useFlagPreference(STAR_ONLY);
  const starsOnly = wrong && starPref;
  const navigate = useNavigate();
  const [lanes, setLanes] = useState<Lane[]>(() => eventIds.map(eventId => ({ eventId })));
  const [loading, setLoading] = useState(true);
  const [scopes, setScopes] = useState<Record<string, JokboScope>>({});
  const [order, setOrder] = useState<MixOrder>("spread");
  const [perLecture, setPerLecture] = useState(false);
  const [queue, setQueue] = useState<JokboItem[] | null>(null);
  const [round, setRound] = useState(0);
  // 시작 화면에서 고른 범위 전부. 이것을 통째로 푼 판만 회독으로 센다(강의마다 1).
  const range = useRef<{ items: JokboItem[]; events: string[] } | null>(null);
  const { bands, setBands, answered, rate, unanswer } = useMarkWriter(splitKey);
  const notes = useItemNotes(splitKey);
  const loadNotes = notes.load;
  const [saved, setSaved] = useState(() => readRun(runKey));
  // 폰↔웹(2026-12-02-jokbo-run-sync): 다른 기기에서 풀던 판도 서버에서 읽어 온다.
  useEffect(() => {
    let alive = true;
    void syncRun(runKey).then(got => { if (alive) setSaved(got); });
    return () => { alive = false; };
  }, [runKey]);
  const [initial, setInitial] = useState<Restored | null>(null);
  const run = useRunHistory();
  const figures = useFreshFigures(useCallback(() => Promise.all(eventIds.map(id =>
    api<JokboResponse>(`/api/jokbo/events/${encodeURIComponent(id)}`).then(got => got.doc).catch(() => null)))
    .then(docs => docs.flatMap(d => d?.items ?? [])), [eventIds]));

  const name = wrong ? "족보 오답 풀기" : only ? "별표 모아풀기" : "족보 모아풀기";
  useEffect(() => { document.title = `${name} · Study_EZ`; }, [name]);
  const [solving, setSolving] = useState<string | null>(null);
  // 플로팅 노트의 「＋강의명」: 지금 푸는 문항의 강의(강의 하나 족보·복습 퀴즈와 같게).
  useNoteLecture(solving);

  useEffect(() => {
    let alive = true;
    void Promise.all(eventIds.map(async (eventId): Promise<Lane> => {
      try {
        const data = await api<JokboResponse>(`/api/jokbo/events/${encodeURIComponent(eventId)}`);
        // 표시를 못 읽어도 풀 수는 있다.
        const got = await api<{ marks: JokboMark[] }>(`/api/jokbo/marks?eventId=${encodeURIComponent(eventId)}`).catch(() => ({ marks: [] as JokboMark[] }));
        if (alive) setBands(prev => ({ ...Object.fromEntries(got.marks.map(m => [mixKey(eventId, m.itemId), m.band])), ...prev }));
        // 메모·별표도 못 읽어도 풀 수는 있다.
        const mine = await api<{ notes: JokboItemNote[] }>(`/api/jokbo/notes?eventId=${encodeURIComponent(eventId)}`).catch(() => ({ notes: [] as JokboItemNote[] }));
        if (alive) loadNotes(mine.notes, n => mixKey(eventId, n.itemId));
        return { eventId, data };
      } catch (cause) {
        return { eventId, error: cause instanceof ApiError && cause.status === 404 ? "족보 없음" : (cause as Error).message };
      }
    })).then(read => { if (alive) { setLanes(read); setLoading(false); } });
    return () => { alive = false; };
  }, [eventIds]);

  const live = lanes.filter((l): l is Lane & { data: JokboResponse } => Boolean(l.data));
  // 같은 교수 문항이 없는 강의도 「같은 교수만」이면 0문항이다(다른 교수 문항으로 채우지 않는다).
  // 처음 범위는 계정 설정(scopePref.ts, 강의 하나 족보와 같은 값). 고른 강의 어디에도 같은 교수 문항이 없으면 「다른 교수까지」.
  // 오답 풀기는 처음부터 오답 전부(「다른 교수까지」)이고 설정을 건드리지 않는다.
  const [chosenScope, setChosenScope] = useJokboScope();
  const fallback: JokboScope = !wrong && chosenScope === "same" && live.some(l => canSame(l.data.doc)) ? "same" : "more";
  const scopeOf = (l: Lane & { data: JokboResponse }): JokboScope => scopes[l.eventId] ?? fallback;
  // 2026-11-24 「5시간 안에 푼 문제 빼기」 제거(사용자 지시): 고른 범위 전부를 낸다.
  const inOnly = (l: Lane, it: JokboItem) => noteKeys(it).some(id => only?.has(mixKey(l.eventId, id)));
  const isStarred = (l: Lane, it: JokboItem) => noteKeys(it).some(id => notes.stars[mixKey(l.eventId, id)]);
  const itemsOf = (l: Lane & { data: JokboResponse }, scope = scopeOf(l), stars = starsOnly) => (wrong
    ? laneItems(l.data.doc, scope).filter(it => inOnly(l, it) && (!stars || isStarred(l, it)))
    : only ? l.data.doc.items.filter(it => inOnly(l, it)) : laneItems(l.data.doc, scope));
  const total = live.reduce((n, l) => n + itemsOf(l).length, 0);
  const choosable = live.filter(l => canSame(l.data.doc));
  const sameOn = live.filter(l => scopeOf(l) === "same").length;
  const state = (scope: JokboScope): boolean | "mixed" => {
    const n = scope === "same" ? sameOn : live.length - sameOn;
    return n === live.length ? true : n ? "mixed" : false;
  };
  const setEverywhere = (scope: JokboScope) => {
    if (!wrong) setChosenScope(scope);
    setScopes(old => ({ ...old, ...Object.fromEntries(live.map(l => [l.eventId, scope])) }));
  };

  const lookup = useMemo(() => new Map(live.map(l => [l.eventId, l.data.doc])), [live]);
  const titleOf = useCallback((item?: JokboItem) => {
    if (!item) return `${name} · ${live.length}개 강의`;
    const doc = lookup.get(splitKey(item.id).eventId);
    return doc ? lectureTitle(doc) : "";
  }, [lookup, live.length, name]);
  const whoOf = useCallback((item: JokboItem) => {
    const { eventId, itemId } = splitKey(item.id);
    const doc = lookup.get(eventId);
    return doc ? professorsOf(doc, itemId) : { kind: "unknown", professors: [] };
  }, [lookup]);

  const play = (items: JokboItem[], from: Restored | null = null) => {
    setInitial(from); setQueue(items); setRound(r => r + 1); run.mark();
  };
  function begin() {
    const parts = live.map(l => tagItems(l.eventId, itemsOf(l)));
    const items = order === "spread" ? spread(parts) : shuffle(parts);
    if (!items.length) return;
    // 별표만 푸는 판은 고른 범위 전부가 아니라 회독으로 세지 않는다.
    range.current = only ? null : { items, events: live.filter((_, i) => parts[i].length).map(l => l.eventId) };
    play(items);
  }
  const retry = (items: JokboItem[]) => play(items);

  /** 저장된 판으로. 고른 강의가 다르면 저장된 조합의 화면으로 옮겨 가서 거기서 되살린다. */
  function resume() {
    if (!saved) return;
    if (!only && !sameEvents(saved.eventIds, eventIds)) {
      navigate(jokboMixHref(saved.eventIds), { state: { [RUN_STATE]: true } });
      return;
    }
    if (loading) return; // 문서를 다 받기 전에 되살리면 문항이 없어 보여 저장된 판을 지우게 된다
    const byKey = new Map(live.flatMap(l => tagItems(l.eventId, l.data.doc.items).map(it => [it.id, it] as const)));
    const got = restoreRun(saved, key => byKey.get(key));
    if (!got) { dropRun(runKey); setSaved(null); return; }
    if (saved.full) range.current = { items: got.items, events: [...new Set(got.items.map(it => splitKey(it.id).eventId))] };
    play(got.items, got);
  }
  useEffect(() => {
    if (!loading && run.wanted()) resume();
  }); // eslint-disable-line react-hooks/exhaustive-deps -- 강의를 다 받은 뒤 한 번(wanted가 한 번만 참)

  const progress = (p: RunProgress) => {
    if (!queue) return;
    if (p.done) dropRun(runKey);
    else saveRun(runKey, toSaved(eventIds, queue, p.results, p.shown, queue === range.current?.items));
  };
  const exit = () => { setQueue(null); setSolving(null); run.clear(); setSaved(readRun(runKey)); };
  const finished = useCallback(() => {
    for (const eventId of range.current?.events ?? [])
      api(`/api/jokbo/events/${encodeURIComponent(eventId)}/rounds`, { method: "POST" }).catch(() => { /* 회독 기록 실패는 끝 화면을 막지 않는다 */ });
  }, []);

  const back = () => (window.history.state?.idx > 0 ? navigate(-1) : navigate("/study"));
  const count = (n: number) => n.toLocaleString("ko-KR");
  const chip = (key: string, label: string, n: number, pressed: boolean | "mixed", disabled: boolean, onClick: () => void) =>
    <button key={key} type="button" aria-pressed={pressed} disabled={disabled} onClick={onClick}
      className={[n ? "" : "is-empty", pressed === "mixed" ? "is-some" : ""].filter(Boolean).join(" ") || undefined}>
      {pressed === true && <Icon.check />}{label}<b>{count(n)}</b></button>;

  if (queue) return (
    <main className="main-quiz-learning jokbo-learning">
      <FigureProvider value={figures}>
        <JokboSolve key={round} items={queue} bands={bands} notes={notes} titleOf={titleOf} hideableTitle whoOf={whoOf}
          initial={initial} onProgress={progress} onItem={it => setSolving(it ? titleOf(it) || null : null)}
          onExit={exit} onLeave={back} onRetry={retry} onAnswered={answered} onRate={rate} onUnanswer={unanswer}
          onFinish={queue === range.current?.items ? finished : undefined} />
      </FigureProvider>
    </main>
  );

  return (
    <main className="main-quiz-learning jokbo-learning is-start mq-mix">
      <section className="mq-start jokbo-start">
        <header className="page-head mq-head"><div>
          <p className="mq-kicker">
            <button type="button" className="quiz-back" onClick={back}>
              <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M10 3 5 8l5 5" /></svg>뒤로
            </button>
            <span className="mq-badge jokbo-badge">족보</span>
          </p>
          <h1>{name} · {eventIds.length}개 강의</h1>
        </div></header>
        {!eventIds.length ? (wrong ? <p className="notice">비어 있음</p> : only
          ? <p className="notice">별표한 문제가 없습니다. 족보를 풀다가 <kbd>`</kbd> 또는 <kbd>~</kbd>(숫자 1 왼쪽 키)를 누르면 그 문제에 별표가 붙습니다.</p>
          : <p className="notice">고른 강의가 없습니다. <Link to="/study">강의 목록</Link>에서 강의를 체크하세요.</p>) : <>
          <section className="mq-today mq-mix-options jokbo-scope" aria-label="족보 모아풀기 시작">
            <div className="mq-today-text">
              {only && !wrong ? null : <div className="mq-mix-tiers">
                <div className="mq-focus" role="group" aria-label="교수">
                  {chip("same", "같은 교수만", live.reduce((n, l) => n + itemsOf(l, "same").length, 0), state("same"),
                    loading || !choosable.length, () => setEverywhere("same"))}
                  {chip("more", "다른 교수까지", live.reduce((n, l) => n + itemsOf(l, "more").length, 0), state("more"),
                    loading || !live.length, () => setEverywhere("more"))}
                </div>
                <button type="button" className="mq-mix-expand" aria-expanded={perLecture} aria-controls="jokbo-mix-lectures"
                  disabled={!live.length} onClick={() => setPerLecture(v => !v)}>강의별<Icon.chevronDown /></button>
              </div>}
              {wrong ? <div className="mq-mix-checks">
                <Toggle checked={starsOnly} onChange={setStarsOnly}>별표만</Toggle>
              </div> : null}
              <div className="mq-mix-modes">
                <div className="mq-mode" role="radiogroup" aria-label="문항 순서">
                  {([["spread", "모아풀기"], ["shuffle", "섞어풀기"]] as [MixOrder, string][]).map(([value, label]) =>
                    <button key={value} type="button" role="radio" aria-checked={order === value} className={order === value ? "is-on" : ""}
                      onClick={() => setOrder(value)}>{label}</button>)}
                </div>
              </div>
            </div>
            <div className="jokbo-start-actions">
              {saved ? <ResumeButton offer={{ ...runPosition(saved), onClick: resume }} /> : null}
              <button className={`mq-start-button${saved ? " is-quiet" : ""}`} disabled={loading || !total} onClick={begin}>
                <Icon.play />시작<span className="mq-card-count" aria-label={`문제 ${total}개`}>{loading ? "…" : count(total)}</span>
              </button>
            </div>
          </section>
          <ul className="mq-mix-list" id="jokbo-mix-lectures" aria-label="고른 강의">
            {lanes.map(l => {
              const n = l.data ? itemsOf(l as Lane & { data: JokboResponse }).length : 0;
              const doc = l.data?.doc;
              return <li key={l.eventId} className={l.error || !n ? "is-off" : undefined}>
                <span className="mq-mix-title">{doc ? lectureTitle(doc) : l.eventId}</span>
                <span className="mq-mix-count">{loading ? "…" : l.error ?? `${count(n)}문항`}</span>
                {(!only || wrong) && perLecture && l.data && doc ? <div className="mq-focus mq-mix-lane-tiers" role="group" aria-label={`${lectureTitle(doc)} 교수`}>
                  {(["same", "more"] as JokboScope[]).map(scope => {
                    const lane = l as Lane & { data: JokboResponse };
                    return chip(scope, scope === "same" ? "같은 교수만" : "다른 교수까지",
                      itemsOf(lane, scope).length, scopeOf(lane) === scope, false,
                      () => setScopes(old => ({ ...old, [l.eventId]: scope })));
                  })}
                </div> : null}
              </li>;
            })}
          </ul>
          {only ? null : <p><Link to="/study">강의 다시 선택</Link></p>}
        </>}
      </section>
    </main>
  );
}
