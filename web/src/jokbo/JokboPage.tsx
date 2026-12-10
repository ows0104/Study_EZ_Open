import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, ApiError } from "../api";
import { useLectureNameHidden } from "../bank/lectureNameHidden";
import { solveShown, useSolveOrder } from "../bank/solveOrder";
import { Toggle } from "../Toggle";
import { useNoteLecture } from "../notes/noteLecture";
import { Icon } from "../shell/icons";
import { MemoBox, type MemoHandle } from "../bank/MineQuestionDialog";
import type { JokboBand, JokboDoc, JokboItem, JokboItemNote, JokboMark, JokboResponse } from "../types/jokbo";
import { JokboBody } from "./JokboBody";
import { fixPathOf } from "./JokboFix";
import { noteKeys, StarButton, useItemNotes, type ItemNotes } from "./itemNotes";
import { ariaKeys, keyToken, matchAction } from "../shortcuts/catalog";
import { Keys, ShortcutButton } from "../shortcuts/ShortcutDialog";
import { useShortcuts } from "../shortcuts/store";
import { FigureProvider, useFreshFigures } from "./figures";
import { RATINGS, shownBand, useMarkWriter } from "./marks";
import {
  changedChoices, grade, needed, otherYears, pickItems, professorsOf, sameItemIds, sameYears, yearsOf,
  type JokboScope, type OtherYear, type Verdict,
} from "./selection";
import {
  dropRun, eventRun, readRun, restoreRun, runPosition, saveRun, syncRun, toSaved, type Restored, type RunResult,
} from "./resume";
import "./runSync";
import { useRunHistory } from "./runHistory";
import { useJokboOrder, useJokboScope } from "./scopePref";
import "../bank/main-quiz.css";
import "../lecture/prequiz.css";
import "./jokbo.css";

/**
 * 강의별 족보 퀴즈(2026-11-13 사용자 지시).
 *
 * 진입 화면에서 범위(같은 교수만 / 다른 교수까지 + 연도)를 고르고 **한 문제씩** 푼다.
 * 고르면 바로 정답·선지별 해설이 나온다.
 *
 * 2026-11-14 개편(사용자 「예습퀴즈 느낌」): 풀이·끝 화면을 예습 퀴즈 틀(머리줄·진행 막대·카드·아래 독)로.
 * (2026-12-03까지는 답을 본 뒤 독에서 모르겠음 · 주의 · 괜찮음을 골라야 넘어갔다. 아래 「표시 단계 없앰」으로 바뀌었다.)
 * 끝 화면은 이번에 오답노트에 넣은 문제를 답·해설과 함께 펼쳐 둔다.
 * 틀리면 서버가 먼저 high(모르겠음)를 붙이고, 사람이 고른 값이 그 뒤에 덮는다.
 *
 * 회독(2026-11-14 사용자 「첫 페이지에서 설정한 만큼 다 풀고 마무리 페이지에 도착했으면 1회독」):
 * 진입 화면에서 고른 범위 전부(또는 끝 화면 「다시 풀기」로 같은 범위 전부)를 끝까지 풀어 끝 화면에 닿으면
 * 서버에 1회독을 남긴다. 「이 문제만 다시 풀기」처럼 일부만 다시 푼 것은 세지 않는다.
 *
 * 표시 단계 없앰(2026-12-03-jokbo-no-rating, 사용자 「모르겠음/주의/괜찮음 표시 좀 고치고 싶은데」→「네, 그렇게 해줘」):
 * 답을 본 뒤 고르는 것이 없다. 틀리면 서버가 오답노트에 담고(high), 맞히면 표시를 건드리지 않는다. Enter로 다음 문제.
 * 맞혔지만 다시 볼 문제는 별표가 맡는다. 실수로 틀린 문제는 답 화면의 「오답노트에서 빼기」나 오답노트에서 뺀다.
 * 예전에 고른 주의(mid)·low 기록은 그대로 둔다 — 새로 만들지 않을 뿐이다.
 *
 * 담기·빼기 두 단추(2026-12-03 사용자 「맞았을때도 오답노트 넣기를 만들자… 오답노트 담기, 빼기로 해서 정오에 따라 기본 선택되도록」):
 * 답 화면의 「다음」이 「오답노트에 담기」·「오답노트에서 빼기」 둘로 나뉜다. 누르면 그대로 쓰고 다음 문제로.
 * 기본(Enter·Space)은 틀리면 담기, 맞으면 빼기, 채점 못 한 문제는 지금 상태 그대로. 빼기가 독의 가장 오른쪽.
 *
 * 메모·별표(2026-12-03-jokbo-memo-star, 사용자 「사실상 복습퀴즈랑 똑같이」): 답을 본 뒤 복습 퀴즈와 같은 「내 메모」 상자,
 * `로 별표. 시작 화면의 「별표만」은 이 강의의 별표 문항만 푼다(회독으로 세지 않는다).
 */
export function JokboPage() {
  const { eventId = "" } = useParams();
  const navigate = useNavigate();
  const [data, setData] = useState<JokboResponse | null>(null);
  const [error, setError] = useState("");
  const [queue, setQueue] = useState<JokboItem[] | null>(null);
  const [round, setRound] = useState(0);
  // 진입 화면에서 고른 범위. 이것을 통째로 푼 판만 회독으로 센다.
  const range = useRef<JokboItem[] | null>(null);
  const split = useCallback((itemId: string) => ({ eventId, itemId }), [eventId]);
  const { bands, setBands, answered, rate, unanswer } = useMarkWriter(split);

  useEffect(() => {
    let alive = true;
    api<{ marks: JokboMark[] }>(`/api/jokbo/marks?eventId=${encodeURIComponent(eventId)}`)
      .then(got => { if (alive) setBands(prev => ({ ...Object.fromEntries(got.marks.map(m => [m.itemId, m.band])), ...prev })); })
      .catch(() => { /* 표시를 못 읽어도 풀 수는 있다 */ });
    return () => { alive = false; };
  }, [eventId, setBands]);
  const notes = useItemNotes(split);
  const loadNotes = notes.load;
  useEffect(() => {
    let alive = true;
    api<{ notes: JokboItemNote[] }>(`/api/jokbo/notes?eventId=${encodeURIComponent(eventId)}`)
      .then(got => { if (alive) loadNotes(got.notes, n => n.itemId); })
      .catch(() => { /* 메모·별표를 못 읽어도 풀 수는 있다 */ });
    return () => { alive = false; };
  }, [eventId, loadNotes]);

  useEffect(() => {
    let alive = true;
    api<JokboResponse>(`/api/jokbo/events/${encodeURIComponent(eventId)}`)
      .then(got => { if (alive) setData(got); })
      .catch((cause: unknown) => {
        if (alive) setError(cause instanceof ApiError && cause.status === 404 ? "이 강의의 족보가 아직 없습니다." : (cause as Error).message);
      });
    return () => { alive = false; };
  }, [eventId]);
  // 플로팅 노트의 「＋강의명」(2026-11-14 사용자: 족보 풀 때도 복습 퀴즈처럼). 이름은 머리줄과 같게.
  useNoteLecture(data ? lectureTitle(data.doc) : null);

  const back = () => (window.history.length > 1 ? navigate(-1) : navigate("/"));
  // 이어풀기(2026-12-01-jokbo-resume): 이 강의의 끝나지 않은 판. 풀이 중이면 새로고침 뒤 바로 그 판으로.
  const runKey = eventRun(eventId);
  const [saved, setSaved] = useState(() => readRun(runKey));
  // 폰↔웹(2026-12-02-jokbo-run-sync): 다른 기기에서 풀던 판도 서버에서 읽어 온다.
  useEffect(() => {
    let alive = true;
    void syncRun(runKey).then(got => { if (alive) setSaved(got); });
    return () => { alive = false; };
  }, [runKey]);
  const [initial, setInitial] = useState<Restored | null>(null);
  const run = useRunHistory();
  const start = (items: JokboItem[], from: Restored | null = null) => {
    setInitial(from); setQueue(items); setRound(r => r + 1); run.mark();
  };
  const startRange = (items: JokboItem[]) => { range.current = items; start(items); };
  const finished = useCallback(() => {
    api(`/api/jokbo/events/${encodeURIComponent(eventId)}/rounds`, { method: "POST" })
      .catch(() => { /* 회독 기록 실패는 끝 화면을 막지 않는다 */ });
  }, [eventId]);
  const figures = useFreshFigures(useCallback(
    () => api<JokboResponse>(`/api/jokbo/events/${encodeURIComponent(eventId)}`).then(got => got.doc.items), [eventId]));

  function resume() {
    if (!data || !saved) return;
    const byId = new Map(data.doc.items.map(it => [it.id, it]));
    const got = restoreRun(saved, id => byId.get(id));
    if (!got) { dropRun(runKey); setSaved(null); return; }
    if (saved.full) range.current = got.items;
    start(got.items, got);
  }
  useEffect(() => {
    if (data && run.wanted()) resume();
  }); // eslint-disable-line react-hooks/exhaustive-deps -- 문서를 받은 뒤 한 번(wanted가 한 번만 참)

  const progress = (p: RunProgress) => {
    if (!queue) return;
    if (p.done) dropRun(runKey);
    else saveRun(runKey, toSaved([eventId], queue, p.results, p.shown, queue === range.current));
  };
  const exit = () => { setQueue(null); run.clear(); setSaved(readRun(runKey)); };

  if (error) return <main className="main-quiz-learning jokbo-learning"><p className="notice is-error">{error}</p></main>;
  if (!data) return <main className="main-quiz-learning jokbo-learning"><p className="event-panel-loading">불러오는 중…</p></main>;
  return (
    <main className={`main-quiz-learning jokbo-learning${queue ? "" : " is-start"}`}>
      <FigureProvider value={figures}>
        {queue
          ? <JokboSolve key={round} items={queue} bands={bands} notes={notes} initial={initial} onProgress={progress}
              titleOf={() => lectureTitle(data.doc)} whoOf={it => professorsOf(data.doc, it.id)}
              onExit={exit} onLeave={back} onRetry={items => start(items)} onAnswered={answered} onRate={rate}
              onUnanswer={unanswer} onFinish={queue === range.current ? finished : undefined} />
          : <JokboStart data={data} onBack={back} onStart={startRange} onStartSome={items => start(items)}
              starred={data.doc.items.filter(it => noteKeys(it).some(k => notes.stars[k]))}
              resume={saved ? { ...runPosition(saved), onClick: resume } : undefined} />}
      </FigureProvider>
    </main>
  );
}


/** 시간표 제목 앞의 분야 머리(「미생물학) 」)를 뗀다 — 강의 패널 제목과 같게. */
export function lectureTitle(doc: JokboDoc): string {
  return doc.lecture.title.replace(/^[^)\s]{1,8}\)\s*/, "");
}

// ─────────────────────────────────────────────── 진입

/** 강의마다 고른 연도 버튼(이 브라우저). 범위·순서는 계정 설정이다(scopePref.ts). */
const STORE = "jokbo-scope:";

type YearChoice = { years: string[] | null; sameYears: string[] | null };

function loadYears(doc: JokboDoc): YearChoice {
  try {
    const raw = localStorage.getItem(STORE + doc.lecture.eventId);
    if (raw) {
      const got = JSON.parse(raw) as { years?: unknown; sameYears?: unknown };
      const list = (v: unknown) => (Array.isArray(v) ? v as string[] : null);
      return { years: list(got.years), sameYears: list(got.sameYears) };
    }
  } catch { /* 저장소가 막혀 있으면 기본값 */ }
  return { years: null, sameYears: null };
}

/** 저장된 연도 중 지금 있는 것. 없으면 전부 켠다. */
function initialYears(buttons: OtherYear[], saved: string[] | null): Set<string> {
  const known = new Set(buttons.map(y => y.key));
  const kept = saved?.filter(k => known.has(k));
  return new Set(kept && kept.length ? kept : buttons.map(y => y.key));
}

/** 연도 버튼 줄: 「전체」 + 연도마다 하나. */
function YearRow({ label, buttons, on, setOn }: {
  label: string; buttons: OtherYear[]; on: Set<string>; setOn: (next: Set<string>) => void;
}) {
  const allOn = buttons.every(y => on.has(y.key));
  const total = new Set(buttons.flatMap(y => y.itemIds)).size;
  function toggle(key: string) {
    const next = new Set(on);
    if (next.has(key)) next.delete(key); else next.add(key);
    setOn(next);
  }
  return (
    <div className="mq-focus jokbo-years" role="group" aria-label={label}>
      <button type="button" aria-pressed={allOn}
        onClick={() => setOn(allOn ? new Set() : new Set(buttons.map(y => y.key)))}>
        {allOn && <Icon.check />}전체<b>{total}</b>
      </button>
      {buttons.map(y => (
        <button key={y.key} type="button" aria-pressed={on.has(y.key)} onClick={() => toggle(y.key)}>
          {on.has(y.key) && <Icon.check />}{y.label}<b>{y.itemIds.length}</b>
        </button>
      ))}
    </div>
  );
}

/** 「이어풀기 k / N」. 끝나지 않은 판이 있을 때만. */
export type ResumeOffer = { at: number; total: number; onClick: () => void };

export function ResumeButton({ offer }: { offer: ResumeOffer }) {
  return (
    <button className="mq-start-button jokbo-resume" onClick={offer.onClick}>
      <Icon.play />이어풀기<span className="mq-card-count" aria-label={`${offer.total}문제 중 ${offer.at}번째`}>{offer.at} / {offer.total}</span>
    </button>
  );
}

function JokboStart({ data, onBack, onStart, onStartSome, starred, resume }: {
  data: JokboResponse; onBack: () => void; onStart: (items: JokboItem[]) => void; resume?: ResumeOffer;
  /** 이 강의의 별표 문항(문서 순서)과, 범위 전부가 아닌 판을 시작하는 길(회독으로 세지 않는다). */
  onStartSome: (items: JokboItem[]) => void; starred: JokboItem[];
}) {
  const doc = data.doc;
  const others = useMemo(() => otherYears(doc), [doc]);
  const sames = useMemo(() => sameYears(doc), [doc]);
  const sameCount = sameItemIds(doc).length;
  const initial = useMemo(() => loadYears(doc), [doc]);
  const [chosenScope, setScope] = useJokboScope();
  // 같은 교수 문항이 없는 강의(교수가 바뀐 강의·CBL)는 이 화면에서만 「다른 교수까지」다. 계정 설정은 그대로.
  const scope: JokboScope = sameCount ? chosenScope : "more";
  const [years, setYears] = useState<Set<string>>(() => initialYears(others, initial.years));
  const [sameOn, setSameOn] = useState<Set<string>>(() => initialYears(sames, initial.sameYears));
  const [order, setOrder] = useJokboOrder();
  const items = pickItems(doc, scope, years, order, sameOn);

  useEffect(() => {
    try {
      localStorage.setItem(STORE + doc.lecture.eventId, JSON.stringify({ years: [...years], sameYears: [...sameOn] }));
    } catch { /* 무시 */ }
  }, [doc.lecture.eventId, years, sameOn]);

  const otherCount = others.reduce((n, y) => n + y.itemIds.length, 0);
  return (
    <section className="mq-start jokbo-start">
      <header className="page-head mq-head">
        <div>
          <p className="mq-kicker">
            <button type="button" className="quiz-back" onClick={onBack}>
              <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M10 3 5 8l5 5" /></svg>뒤로
            </button>
            <span className="mq-badge jokbo-badge">족보</span>
            {data.audience === "admin" ? <span className="jokbo-admin-tag">관리자만</span> : null}
          </p>
          <h1>{lectureTitle(doc)}</h1>
          {doc.lecture.currentProfessors.length ? <p className="jokbo-prof">{doc.lecture.currentProfessors.join(", ")}</p> : null}
        </div>
      </header>

      <div className="mq-stats">
        <div><span>전체</span><b>{doc.items.length}</b></div>
        <div className="is-recalled"><span>같은 교수</span><b>{sameCount}</b></div>
        <div><span>다른 교수</span><b>{otherCount}</b></div>
      </div>

      <section className="mq-today jokbo-scope" aria-label="범위">
        <div className="mq-today-text">
          <div className="mq-focus jokbo-scope-main" role="radiogroup" aria-label="교수">
            <button type="button" role="radio" aria-checked={scope === "same"} aria-pressed={scope === "same"}
              disabled={!sameCount} className={sameCount ? undefined : "is-empty"} onClick={() => setScope("same")}>
              {scope === "same" && <Icon.check />}같은 교수만<b>{sameCount}</b>
            </button>
            <button type="button" role="radio" aria-checked={scope === "more"} aria-pressed={scope === "more"}
              disabled={!otherCount} className={otherCount ? undefined : "is-empty"} onClick={() => setScope("more")}>
              {scope === "more" && <Icon.check />}다른 교수까지<b>{sameCount + otherCount}</b>
            </button>
          </div>
          {sames.length > 1 ? <YearRow label="같은 교수 연도" buttons={sames} on={sameOn} setOn={setSameOn} /> : null}
          {scope === "more" && others.length ? <YearRow label="다른 교수 연도" buttons={others} on={years} setOn={setYears} /> : null}
          <div className="mq-focus jokbo-order" role="radiogroup" aria-label="순서">
            {([["new", "최신 해부터"], ["old", "오래된 해부터"]] as const).map(([key, label]) => (
              <button key={key} type="button" role="radio" aria-checked={order === key} aria-pressed={order === key}
                onClick={() => setOrder(key)}>
                {order === key && <Icon.check />}{label}
              </button>
            ))}
          </div>
        </div>
        <div className="jokbo-start-actions">
          {resume ? <ResumeButton offer={resume} /> : null}
          {starred.length ? <button className="mq-start-button is-quiet jokbo-star-start" onClick={() => onStartSome(starred)}>
            <span aria-hidden="true">★</span>별표만<span className="mq-card-count" aria-label={`별표 문제 ${starred.length}개`}>{starred.length}</span>
          </button> : null}
          <button className={`mq-start-button${resume ? " is-quiet" : ""}`} disabled={!items.length} onClick={() => onStart(items)}>
            <Icon.play />시작<span className="mq-card-count" aria-label={`문제 ${items.length}개`}>{items.length}</span>
          </button>
        </div>
      </section>
    </section>
  );
}

// ─────────────────────────────────────────────── 풀이

/** `before`: 표시를 고르기 직전의 값(틀리면 서버가 붙인 high 포함). z로 되돌리면 이 값으로 돌린다. */
type Result = RunResult;

/** 판 진행(이어풀기 저장용). `done`: 끝 화면. */
export type RunProgress = { results: Result[]; shown: boolean; done: boolean };

const BACK_ICON = (
  <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M10 3 5 8l5 5" /></svg>
);

/**
 * 풀이·끝 화면. 강의 하나 족보와 족보 모아풀기(`JokboMix`)가 같이 쓴다(2026-11-18).
 * `titleOf`: 머리줄 강의 제목(문항이 없으면 끝 화면), `whoOf`: 그 문항의 출제 구획·교수.
 */
export function JokboSolve({ items, initial, onProgress, titleOf, hideableTitle, whoOf, bands, notes, onItem, onExit, onLeave, onRetry, onAnswered, onRate, onUnanswer, onFinish }: {
  items: JokboItem[];
  /** 내 메모·별표(2026-12-03-jokbo-memo-star). */
  notes: ItemNotes;
  /** 지금 문항이 바뀔 때(끝 화면은 undefined). 모아풀기가 플로팅 노트 「＋강의명」에 그 문항의 강의를 알린다. */
  onItem?: (item?: JokboItem) => void;
  /** 이어풀기로 되살린 판(2026-12-01-jokbo-resume). 없으면 처음부터. */
  initial?: Restored | null;
  /** 첫 답 뒤로 답·표시·되돌리기마다. 새 판은 첫 답 전에는 부르지 않는다(저장된 판을 덮지 않게). */
  onProgress?: (progress: RunProgress) => void;
  titleOf: (item?: JokboItem) => string;
  /** 족보 모아풀기(2026-11-24): 우상단 「강의명 숨기기」 스위치를 그린다. */
  hideableTitle?: boolean;
  whoOf: (item: JokboItem) => { kind: string; professors: string[] };
  bands: Record<string, JokboBand | null>;
  onExit: () => void; onLeave: () => void; onRetry: (items: JokboItem[]) => void;
  onAnswered: (itemId: string, verdict: Verdict) => void;
  onRate: (itemId: string, band: JokboBand | null) => void;
  /** z로 고른 답을 취소한다. 채점 기록과 그 답으로 붙은 표시를 답 전으로 돌린다. */
  onUnanswer: (itemId: string, verdict: Verdict) => void;
  /** 고른 범위 전부를 푸는 판이면 있다. 끝 화면에 닿을 때 한 번 부른다(회독 1). */
  onFinish?: () => void;
}) {
  const [results, setResults] = useState<Result[]>(() => initial?.results ?? []);
  const [index, setIndex] = useState(() => results.filter(r => r.band !== undefined).length);
  const [shown, setShown] = useState(() => Boolean(initial?.shown));
  const [picked, setPicked] = useState<number[]>(() => (initial?.shown ? results[results.length - 1].picked : []));
  // 되살린 답은 Z로 답 선택까지 취소하지 않는다 — 답 취소에 쓰는 서버 이전 값이 새로고침 전 메모리에만 있었다.
  const floor = initial?.results.length ?? 0;
  const [titleHidden, setTitleHidden] = useLectureNameHidden();
  const item = items[index] as JokboItem | undefined;
  const [memoError, setMemoError] = useState("");
  const onItemRef = useRef(onItem);
  onItemRef.current = onItem;
  useEffect(() => { onItemRef.current?.(item); }, [item]);
  // 합친 문제는 다른 해 사본의 ID로 붙은 별표·메모도 이 문항의 것으로 보인다. 쓰기는 대표 ID로.
  const starKey = item ? noteKeys(item).find(k => notes.stars[k]) : undefined;
  const memo = item ? noteKeys(item).map(k => notes.memos[k]).find(Boolean) ?? "" : "";
  const toggleStar = notes.toggleStar;
  const star = useCallback(() => { if (item) toggleStar(starKey ?? item.id); }, [item, starKey, toggleStar]);
  const verdict = shown ? results[results.length - 1]?.verdict : undefined;
  // 지금 이 문항이 오답노트에 있는가(이번에 틀렸거나 전부터 담겨 있던 것).
  const kept = item ? bands[item.id] ?? null : null;
  // 답 화면의 기본 선택: 틀리면 담기, 맞으면 빼기, 채점 못 한 문제는 지금 상태 그대로.
  const keepByDefault = verdict === "wrong" || (verdict !== "correct" && Boolean(kept));

  const reveal = useCallback((choice: number[]) => {
    if (!item || shown) return;
    const v: Verdict = choice.length ? grade(item, choice) : (item.answerStatus === "missing" ? "ungraded" : "wrong");
    setPicked(choice);
    setShown(true);
    setResults(prev => [...prev, { item, verdict: v, picked: choice }]);
    onAnswered(item.id, v);
  }, [item, shown, onAnswered]);

  /**
   * 담기(keep=true)·빼기(false)를 쓰고 다음 문제로. 담기는 지금 표시(틀려서 붙은 high·전부터 있던 값)를 지키고, 없으면 high.
   * 넘기기 전 값을 before에 적어 둔다 — z가 이 값으로 돌린다.
   */
  const next = useCallback((keep: boolean) => {
    if (!item || !shown) return;
    const now = item.id in bands ? bands[item.id] : null;
    const band = keep ? now ?? "high" : null;
    if (band !== now) onRate(item.id, band);
    setResults(prev => prev.map((r, i) => (i === prev.length - 1 ? { ...r, band: shownBand(band), before: now } : r)));
    setIndex(i => i + 1);
    setPicked([]);
    setShown(false);
    window.scrollTo({ top: 0 });
  }, [item, shown, bands, onRate]);

  /**
   * z: 직전 화면으로 한 칸씩, 이번 판 처음까지(2026-11-15 도입, 2026-11-24 사용자 「일반 복습 강의처럼 체크한 답도 취소」).
   *   표시를 고른 뒤 → 그 문제 답 화면. 오답노트 표시는 고르기 전 값으로.
   *   답 화면     → 고르기 전 문제 화면. 고른 답의 채점 기록·그 답으로 붙은 표시도 답 전으로.
   * 끝 화면에서도 된다. 회독은 끝 화면에 처음 닿을 때 센 그대로다.
   */
  const undo = useCallback(() => {
    const last = results[results.length - 1];
    if (!last) return;
    if (shown) {
      if (results.length <= floor) return;
      onUnanswer(last.item.id, last.verdict);
      setResults(prev => prev.slice(0, -1));
      setPicked([]);
      setShown(false);
    } else {
      if (last.band === undefined) return;
      // 담기·빼기로 바꾼 표시를 넘기기 전 값으로(같은 값이면 쓰지 않는다).
      onRate(last.item.id, last.before ?? null);
      setResults(prev => prev.map((r, i) => (i === prev.length - 1 ? { ...r, band: undefined, before: undefined } : r)));
      setIndex(i => i - 1);
      setPicked(last.picked);
      setShown(true);
    }
    window.scrollTo({ top: 0 });
  }, [shown, results, floor, onRate, onUnanswer]);

  const pick = useCallback((n: number) => {
    if (!item || shown) return;
    if (needed(item) === 1) { reveal([n]); return; }
    setPicked(prev => (prev.includes(n) ? prev.filter(x => x !== n) : [...prev, n]));
  }, [item, shown, reveal]);

  // 단축키는 사용자가 바꿀 수 있다(2026-12-03, shortcuts/catalog.ts의 jokbo.*). 앞면 = 답을 보기 전, 뒷면 = 답 화면.
  const { bindings } = useShortcuts();
  const phase = shown ? "back" : "front";
  /** M으로 여는 메모 입력(2026-12-09-quiz-memo). 답 화면에서만 메모 상자가 있다. */
  const memoBox = useRef<MemoHandle>(null);
  /** 카드 묶음(문제 · 정답·해설 · 메모)의 차례·보임 — 설정 「순서」의 족보 퀴즈(bank/solveOrder.ts). */
  const cardOrder = useSolveOrder("jokbo");
  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.repeat || event.isComposing) return;
      if (event.target instanceof HTMLElement
        && event.target.closest("input, textarea, select, [contenteditable]:not([contenteditable='false'])")) return;
      if (document.querySelector("dialog[open], [role='dialog'][aria-modal='true']")) return;
      const action = matchAction(bindings, "jokbo", phase, keyToken(event));
      if (!action) return;
      // 되돌리기는 끝 화면에서도 된다.
      if (action === "jokbo.undo") { event.preventDefault(); undo(); return; }
      if (!item) return;
      const n = Number(/^jokbo\.pick([1-9])$/.exec(action)?.[1] ?? 0);
      if (n) {
        if (n <= item.choices.length) { event.preventDefault(); pick(n); }
        return;
      }
      event.preventDefault();
      // 별표는 답을 보기 전·본 뒤 모두.
      if (action === "jokbo.star") star();
      else if (action === "jokbo.reveal") reveal(picked);
      else if (action === "jokbo.next") next(keepByDefault);
      else if (action === "jokbo.keep") next(true);
      else if (action === "jokbo.drop") next(false);
      else if (action === "jokbo.memo") memoBox.current?.edit();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [item, phase, picked, pick, reveal, next, undo, star, keepByDefault, bindings]);

  // 끝 화면에 닿으면 한 번만. 판마다 새로 마운트된다(key=round).
  const counted = useRef(false);
  const done = !item;

  // 이어풀기 저장: 이 판이 첫 답을 고른 뒤부터(되살린 판은 처음부터).
  const owned = useRef(Boolean(initial));
  const progressRef = useRef(onProgress);
  progressRef.current = onProgress;
  useEffect(() => {
    if (!owned.current && !results.length) return;
    owned.current = true;
    progressRef.current?.({ results, shown, done });
  }, [results, shown, done]);
  useEffect(() => {
    if (!done || counted.current || !onFinish) return;
    counted.current = true;
    onFinish();
  }, [done, onFinish]);

  const head = (
    <header className="pq-head">
      <p className="pq-kicker">
        <button type="button" className="quiz-back" onClick={onExit}>{BACK_ICON}뒤로</button>
        <span className="pq-badge jokbo-badge">족보</span>
        {!(item && hideableTitle && titleHidden) && <span className="pq-title">{titleOf(item)}</span>}
      </p>
      {item && <span className="main-quiz-tools">
        {hideableTitle && <Toggle checked={titleHidden} className="mq-timer-switch" onChange={setTitleHidden}>강의명 숨기기</Toggle>}
        <ShortcutButton context="jokbo" phase={phase} kinds={item.choices.length ? ["choices"] : []} />
      </span>}
    </header>
  );

  if (!item) return <JokboDone head={head} items={items} results={results} bands={bands} onLeave={onLeave} onRetry={onRetry} />;

  const who = whoOf(item);
  const asked = yearsOf(item);
  // 반복 표시: 합친 사본의 연도가 정본이고, 없으면 원천이 적어 둔 반복 연도(다른 강의로 간 사본 포함).
  const repeat = asked.length > 1 ? asked : item.repeatYears?.length ? item.repeatYears : [];
  const changed = new Set(changedChoices(item, items[index - 1]));
  const need = needed(item);
  const starButton = <StarButton on={Boolean(starKey)} onToggle={star} keys={bindings["jokbo.star"]} className="jokbo-dock-star" />;
  return (
    <section className="prequiz-learning quiz jokbo-solve">
      {head}
      <div className="pq-progress" aria-live="polite">
        <h2 className="pq-count">족보 {index + 1} / {items.length}</h2>
        <span className="pq-track jokbo-track" aria-hidden="true"><i style={{ width: `${(index / items.length) * 100}%` }} /></span>
      </div>

      <div className="pq-card jokbo-card">
        <div className="jokbo-meta">
          <span className={`jokbo-who is-${who.kind}`}>{item.yearLabel} {who.professors.join(", ") || "교수 미상"}</span>
          <span className="jokbo-num">{item.number}번</span>
          {repeat.length > 1 ? <span className="jokbo-repeat">출제 {repeat.join("·")}</span> : null}
          {changed.size ? <span className="jokbo-variant">변형 · 바뀐 선지 {changed.size}</span> : null}
        </div>
        {/* 세 묶음을 설정한 차례로 세운다. 답을 보기 전에는 문제만 있다. 묶음의 key는 이름이라 답을 펴도 문제 묶음은 그대로 남는다. */}
        {cardOrder.order.filter(id => id === "question" || (shown && (id === "answer" || (id === "memo" && solveShown(cardOrder, "memo"))))).map(id => (
          <div key={id} className={`jokbo-block is-${id}`}>
            {id === "memo" ? <>
              <MemoBox key={`memo:${item.id}`} handle={memoBox} keys={bindings["jokbo.memo"]} value={memo} path={notes.memoPath(item.id)} disabled={false}
                onEditing={() => setMemoError("")} onSaved={text => notes.setMemo(item.id, text)} onError={setMemoError} />
              {memoError ? <p className="notice is-error" role="alert">{memoError}</p> : null}
            </> : <>
              <JokboBody part={id as "question" | "answer"} item={item} picked={picked} revealed={shown} verdict={verdict} changed={changed} onPick={pick} eagerImages
                pickKeys={n => ariaKeys(bindings[`jokbo.pick${n}`])} fixPath={fixPathOf(notes.memoPath(item.id))} />
              {id === "question" && !shown && need > 1 ? <p className="bank-note jokbo-need">{need}개</p> : null}
            </>}
          </div>
        ))}
      </div>

      <div className="quiz-bar pq-dock jokbo-dock" aria-label={shown ? "다음" : "답"}>
        {shown ? <>
          {starButton}
          <button className={`quiz-grade jokbo-rate jokbo-put is-unknown${keepByDefault ? " is-default" : ""}`}
            onClick={() => next(true)} aria-keyshortcuts={ariaKeys([...(keepByDefault ? bindings["jokbo.next"] : []), ...bindings["jokbo.keep"]])}>
            <span className="quiz-grade-name">오답노트에 담기 <Keys keys={[...bindings["jokbo.keep"], ...(keepByDefault ? bindings["jokbo.next"] : [])]} /></span>
          </button>
          <button className={`quiz-grade jokbo-rate jokbo-drop is-fine${keepByDefault ? "" : " is-default"}`}
            onClick={() => next(false)} aria-keyshortcuts={ariaKeys([...(keepByDefault ? [] : bindings["jokbo.next"]), ...bindings["jokbo.drop"]])}>
            <span className="quiz-grade-name">오답노트에서 빼기 <Keys keys={[...bindings["jokbo.drop"], ...(keepByDefault ? [] : bindings["jokbo.next"])]} /></span>
          </button>
        </> : <>
          {starButton}
          <button className="quiz-submit jokbo-reveal" onClick={() => reveal(picked)}
            disabled={need > 1 && picked.length !== need && picked.length !== 0}
            aria-keyshortcuts={ariaKeys(bindings["jokbo.reveal"])}>{picked.length ? "확인" : "답 보기"} <Keys keys={bindings["jokbo.reveal"]} /></button>
        </>}
      </div>
    </section>
  );
}

// ─────────────────────────────────────────────── 끝

/** 예습 퀴즈 완료 화면처럼: 요약 상자, 그 아래 이번에 오답노트에 넣은 문제를 답·해설과 함께 펼친다. */
function JokboDone({ head, items, results, bands, onLeave, onRetry }: {
  head: ReactNode; items: JokboItem[]; results: Result[];
  bands: Record<string, JokboBand | null>;
  onLeave: () => void; onRetry: (items: JokboItem[]) => void;
}) {
  const kept = results.filter(r => r.band);
  const right = results.filter(r => r.verdict === "correct").length;
  const wrong = results.filter(r => r.verdict === "wrong").length;
  return (
    <section className="prequiz-learning pq-done jokbo-done">
      {head}
      <div className="pq-today jokbo-today">
        <div className="pq-today-text">
          <h2>족보 완료</h2>
          <p><b>{results.length}</b>문항 · 맞힘 <b>{right}</b>
            {wrong ? <> · 틀림 <b className="jokbo-count-unknown">{wrong}</b></> : null}
            {kept.length ? <> · 오답노트 <b>{kept.length}</b></> : null}</p>
        </div>
        <div className="pq-actions">
          <button className="pill-button" onClick={() => onRetry(items)}>다시 풀기</button>
          <button className="pq-start-button jokbo-finish" onClick={onLeave}>족보 마치기</button>
        </div>
      </div>

      {kept.length ? (
        <section className="prequiz-difficult jokbo-kept">
          <header className="prequiz-difficult-head">
            <h3>오답노트에 있는 문제 <b>{kept.length}</b></h3>
            <span className="jokbo-kept-tools">
              <Link className="pill-button" to="/wrong-notes">오답노트</Link>
              <button className="pill-button" onClick={() => onRetry(kept.map(r => r.item))}>이 문제만 다시 풀기</button>
            </span>
          </header>
          <ol className="jokbo-kept-list">
            {kept.map((r, i) => {
              const now = r.item.id in bands ? shownBand(bands[r.item.id]) : (r.band ?? null);
              const label = RATINGS.find(x => x.key === now) ?? RATINGS[2];
              return (
                <li key={r.item.id} className={`jokbo-kept-card is-${label.tone}`}>
                  <div className="jokbo-meta">
                    <span className="jokbo-kept-index">{i + 1}</span>
                    {r.verdict === "wrong" ? <span className="jokbo-rating-tag is-unknown">틀림</span>
                      : now === null ? <span className="jokbo-rating-tag is-fine">뺌</span> : null}
                    <span className="jokbo-who">{r.item.yearLabel}</span>
                    <span className="jokbo-num">{r.item.number}번</span>
                  </div>
                  <JokboBody item={r.item} picked={r.picked} revealed verdict={r.verdict} />
                </li>
              );
            })}
          </ol>
        </section>
      ) : null}
    </section>
  );
}
