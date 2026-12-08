import { Link } from "react-router-dom";
import { lazy, Suspense, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { api } from "../api";
import { AnswerBody, QuestionBody } from "../bank/BankQuestion";
import { MemoBox } from "../bank/MineQuestionDialog";
import { mixHref } from "../bank/mixLinks";
import { StarButton } from "../jokbo/itemNotes";
import { mcqChoices, recallChoices, useQuizMode, type QuizMode } from "../bank/quizMode";
import { useFlagPreference } from "../preferences";
import { Toggle } from "../Toggle";
import type { BankTier } from "../types/bank";
import type { RootAnswer, RootQuestionDetail, RootWrongNote, RootWrongNotes } from "../types/rootLearning";
import { Group, LecturePicker, RemoveButton, ShowAllButton, SolveLink, STAR_ONLY, StarOnlyToggle, useRemoveConfirm, type PickLecture } from "./parts";

const PdfSlides = lazy(() => import("../bank/RootPdfSlides").then(m => ({ default: m.RootPdfSlides })));
const JokboSlides = lazy(() => import("../bank/RootPdfSlides").then(m => ({ default: m.RootJokboSlides })));

/**
 * 오답노트 퀴즈 탭(docs/changes/2026-12-08-wrong-notes-redesign).
 *
 * 담긴 것: 복습 퀴즈(Main-Quiz)에서 마지막 평가가 Again인 문항. 다음에 Hard 이상으로 평가하면 저절로 빠지고,
 * 여기서 X로 빼면 다시 Again으로 평가할 때까지 빠져 있다. 여기서 답을 보는 것은 학습 기록에 남지 않는다.
 *
 * 목록은 가볍다(그림·선지·답 없음). 카드가 화면 가까이 오면 그 문항의 상세를 받아 풀이 화면과 같은 앞면·답면을 그린다.
 * 객관식 스위치는 풀이 화면과 같은 설정이다: 켜면 선지가 있는 문항은 선지로, 끄면 「선지 보기」로 편다.
 * 근거 슬라이드는 답을 연 뒤에도 접혀 있고, 펼 때 그린다.
 * 별표(2026-12-08-mq-star): 카드 머리줄 오른쪽 별표 단추로 켜고 끈다(풀이 화면의 별표 키와 같은 기록).
 * 별표 문항은 오답이 아니어도 실린다(`wrong` 거짓) — 그 카드에는 X가 없고, 「퀴즈로 풀기」(오답 풀기)에도 들어가지 않는다.
 * 별표를 떼도 카드는 이번 화면에 그대로 남고, 다음에 들어오면 없다(X로 뺀 것과 같다).
 * 머리의 「별표 모아풀기」는 강의 거르기와 상관없이 고른 블럭(2026-12-08-wrongnote-block)의 별표 문항 전부를 푼다(`/study/mix?…&starred=1`, 족보 탭의 것과 같은 자리).
 */
const TIER_LABEL: Record<BankTier, string> = { Essential: "Must-Know", Core: "Core", Important: "Important", Optional: "Optional" };
const base = (n: { subject: string; runId: string }) => `/api/root-learning/lectures/${encodeURIComponent(n.subject)}/${encodeURIComponent(n.runId)}`;
const lectureKey = (n: { subject: string; runId: string }) => `${n.subject}/${n.runId}`;
const noteKey = (n: RootWrongNote) => `${lectureKey(n)}/${n.questionId}`;

export function QuizNotes({ data, switcher, picker }: { data: RootWrongNotes; switcher: ReactNode; picker: ReactNode }) {
  const [gone, setGone] = useState<ReadonlySet<string>>(new Set());
  const [off, setOff] = useState<ReadonlySet<string>>(new Set());
  const [starPref, setStarOnly] = useFlagPreference(STAR_ONLY);
  const starOnly = starPref && data.stars; // 옛 서버(stars 거짓)에서는 걸러지지 않는다
  // 이 화면에서 바꾼 별표(키 → 켜짐). 서버 값(note.starred) 위에 덮는다.
  const [stars, setStars] = useState<Readonly<Record<string, boolean>>>({});
  const starQueue = useRef<Record<string, Promise<unknown>>>({});
  const isStarred = (n: RootWrongNote) => stars[noteKey(n)] ?? n.starred;
  const star = (note: RootWrongNote) => {
    const key = noteKey(note), next = !isStarred(note);
    setError("");
    setStars(prev => ({ ...prev, [key]: next }));
    starQueue.current[key] = (starQueue.current[key] ?? Promise.resolve())
      .then(() => api(`${base(note)}/questions/${encodeURIComponent(note.questionId)}/star`,
        { method: "PUT", body: JSON.stringify({ requestId: crypto.randomUUID(), starred: next }) }))
      .catch((cause: unknown) => { setStars(prev => ({ ...prev, [key]: !next })); setError((cause as Error).message); });
  };
  const [showAll, setShowAll] = useState(false);
  const [mode, setMode] = useQuizMode();
  const [error, setError] = useState("");
  const confirm = useRemoveConfirm();
  const lectures = useMemo<PickLecture[]>(() => data.lectures.map(l => ({ id: lectureKey(l), label: l.title, count: l.count })), [data]);

  const write = (note: RootWrongNote, removed: boolean) => {
    setError("");
    setGone(prev => { const next = new Set(prev); if (removed) next.add(noteKey(note)); else next.delete(noteKey(note)); return next; });
    api(`${base(note)}/questions/${encodeURIComponent(note.questionId)}/wrong-note`,
      { method: "PUT", body: JSON.stringify({ requestId: crypto.randomUUID(), removed }) })
      .catch((cause: unknown) => {
        // 저장하지 못했으면 화면을 되돌린다 — 다음에 들어왔을 때와 다르게 보이지 않게.
        setGone(prev => { const next = new Set(prev); if (removed) next.delete(noteKey(note)); else next.add(noteKey(note)); return next; });
        setError((cause as Error).message);
      });
  };

  const inLecture = data.items.filter(n => !off.has(lectureKey(n)));
  const shown = inLecture.filter(n => !starOnly || isStarred(n));
  // 「퀴즈로 풀기」는 오답만 낸다(별표로만 담긴 문항은 세지 않는다).
  const left = shown.filter(n => !gone.has(noteKey(n)) && n.wrong !== false);
  const solve = useMemo(() => {
    const keys = new Set(left.map(lectureKey));
    return `${mixHref(data.lectures.filter(l => keys.has(lectureKey(l))))}&wrong=1`;
  }, [left, data]);

  // 별표 모아풀기: 강의 거르기와 상관없이 이 블럭에서 별표가 붙은 문항이 있는 강의 전부(목록이 블럭만이다).
  const starredAll = data.items.filter(isStarred);
  const starredSolve = useMemo(() => {
    const keys = new Set(starredAll.map(lectureKey));
    return `${mixHref(data.lectures.filter(l => keys.has(lectureKey(l))))}&starred=1`;
  }, [starredAll, data]);

  let index = 0;
  return (
    <>
      <header className="page-head mq-head wn-head">
        <div className="wn-title"><h1>오답노트</h1>{picker}</div>
        <div className="wn-head-actions">
          {data.stars && starredAll.length ? <Link className="pill-button jokbo-star-link" to={starredSolve}>
            <span aria-hidden="true">★</span> 별표 모아풀기 <b>{starredAll.length}</b></Link> : null}
          <SolveLink to={solve} count={left.length} />
        </div>
      </header>
      {switcher}
      {data.items.length ? (
        <div className="wn-bar">
          <LecturePicker lectures={lectures} off={off} onChange={setOff} />
          {data.stars ? <StarOnlyToggle on={starOnly} count={inLecture.filter(isStarred).length} onChange={setStarOnly} /> : null}
          <Toggle checked={mode === "mcq"} onChange={on => setMode(on ? "mcq" : "recall")} className="wn-toggle">객관식</Toggle>
          <ShowAllButton on={showAll} onToggle={() => setShowAll(v => !v)} />
        </div>
      ) : null}
      {error ? <p className="notice is-error" role="alert">{error}</p> : null}

      {data.lectures.map(l => {
        const rows = shown.filter(n => lectureKey(n) === lectureKey(l));
        if (!rows.length) return null;
        const first = index;
        index += rows.length;
        return (
          <Group key={lectureKey(l)} label={l.title} count={rows.length}>
            {rows.map((n, i) => (
              <QuizCard key={noteKey(n)} note={n} index={first + i + 1} open={showAll} mode={mode} stars={data.stars}
                starred={isStarred(n)} onStar={() => star(n)}
                removed={gone.has(noteKey(n))} onRemove={() => confirm.ask(() => write(n, true))} onRestore={() => write(n, false)} />
            ))}
          </Group>
        );
      })}
      {data.items.length ? null : <p className="wn-note-line">비어 있음</p>}
      {confirm.dialog}
    </>
  );
}

function QuizCard({ note, index, open, mode, stars, starred, onStar, removed, onRemove, onRestore }: {
  note: RootWrongNote; index: number; open: boolean; mode: QuizMode; stars: boolean; starred: boolean; onStar: () => void;
  removed: boolean; onRemove: () => void; onRestore: () => void;
}) {
  const [detail, setDetail] = useState<RootQuestionDetail | null>(null);
  const [failed, setFailed] = useState("");
  const [near, setNear] = useState(false);
  const [opened, setOpened] = useState(false);
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [choicesShown, setChoicesShown] = useState(false);
  const [memo, setMemo] = useState<string | null>(null);
  const [memoError, setMemoError] = useState("");
  const card = useRef<HTMLLIElement>(null);
  const wanted = (near || open || opened) && !removed;

  // 화면 가까이 온 카드만 상세를 받는다(그림·선지·답·근거 주소).
  useEffect(() => {
    const el = card.current;
    if (!el || near) return;
    if (typeof IntersectionObserver === "undefined") { setNear(true); return; }
    const seen = new IntersectionObserver(found => { if (found.some(f => f.isIntersecting)) setNear(true); }, { rootMargin: "600px 0px" });
    seen.observe(el);
    return () => seen.disconnect();
  }, [near]);
  useEffect(() => {
    if (!wanted || detail || failed) return;
    let alive = true;
    api<RootQuestionDetail>(`${base(note)}/questions/${encodeURIComponent(note.questionId)}/detail`)
      .then(got => { if (alive) setDetail(got); })
      .catch((cause: unknown) => { if (alive) setFailed((cause as Error).message); });
    return () => { alive = false; };
  }, [wanted, detail, failed, note]);

  const q = detail?.question ?? note.question;
  const revealed = (open || opened) && detail !== null;
  const answer: RootAnswer | null = revealed ? detail.answer : null;
  // 순서 맞추기 문항은 여기서 순서를 놓지 않는다 — 문제를 보고 답을 연다.
  const ordering = Boolean(q.order_items?.length);
  const mcq = mode === "mcq" && !ordering ? mcqChoices(q, answer) : null;
  const recallSet = !mcq && !ordering ? recallChoices(q, answer) : null;
  const set = mcq ?? recallSet;

  function pick(id: string) {
    if (revealed) return;
    // 풀이 화면과 같다: 나눠 묻는 문항은 묶음마다 하나, 객관식 모드는 여럿(정답 개수를 알리지 않는다).
    const group = set?.groups?.find(g => g.ids.includes(id));
    const single = !group && !mcq && (q.format === "mcq" || (!!recallSet && q.format !== "list"));
    const next = new Set(single ? [] : [...picked].filter(other => !group || other === id || !group.ids.includes(other)));
    if (picked.has(id) && !single) next.delete(id); else next.add(id);
    setPicked(next);
  }

  const head = (
    <div className="jokbo-meta">
      <span className="jokbo-note-index">{index}</span>
      <span className="wn-tier">{TIER_LABEL[q.tier] ?? q.tier}</span>
      {note.wrongCount ? <span className="jokbo-note-wrong">틀림 {note.wrongCount}</span> : null}
      {/* 별표 단추는 족보 카드와 같은 자리. 별표로만 담긴 카드(오답 아님)에는 X가 없다 — 별표를 떼면 빠진다. */}
      {stars && !removed ? <StarButton on={starred} onToggle={onStar} /> : null}
      {note.wrong === false ? null : <RemoveButton removed={removed} onRemove={onRemove} onRestore={onRestore} />}
    </div>
  );
  if (removed) return <li ref={card} className="quiz-card bank-card jokbo-card jokbo-note is-gone">{head}<p className="wn-gone-stem">{note.question.question}</p></li>;

  const slides = (answer?.pdfSlides?.length ?? 0) + (answer?.jokboPdfSlides?.length ?? 0);
  return (
    <li ref={card} className={`quiz-card bank-card jokbo-card jokbo-note${stars && starred ? " is-starred" : ""}`}>
      {head}
      <QuestionBody question={q} answer={answer} picked={picked} onPick={pick} photoViewer
        showOptions={mcq ? true : recallSet ? choicesShown : true} showChoiceScore={false} markChoices
        recallChoices={set?.choices} choiceCorrectIds={set?.correct} choiceHint={!mcq}
        choiceNotes={answer?.mcqWrongNotes} choiceGroups={set?.groups} />
      {failed ? <p className="notice is-error" role="alert">{failed}</p> : null}
      {answer ? <>
        <hr className="quiz-line" />
        <AnswerBody question={q} answer={answer} reviewInline={false} />
        <MemoBox value={memo ?? answer.memo ?? ""} path={`${base(note)}/questions/${encodeURIComponent(note.questionId)}/memo`} disabled={false}
          onEditing={() => setMemoError("")} onSaved={setMemo} onError={setMemoError} />
        {memoError ? <p className="notice is-error" role="alert">{memoError}</p> : null}
        {slides ? <Evidence answer={answer} count={slides} /> : null}
      </> : (
        <div className="wn-foot">
          <button type="button" className="pill-button" disabled={opened && !detail && !failed} onClick={() => { setFailed(""); setOpened(true); }}>
            {opened && !detail && !failed ? "불러오는 중…" : "정답 보기"}
          </button>
          {recallSet && !choicesShown ? <button type="button" className="pill-button" onClick={() => setChoicesShown(true)}>선지 보기</button> : null}
        </div>
      )}
    </li>
  );
}

/** 근거 슬라이드. 접힌 채로 두고 펼 때 그린다. 족보가 핵심 근거면 족보를 먼저(풀이 화면과 같은 순서). */
function Evidence({ answer, count }: { answer: RootAnswer; count: number }) {
  const [open, setOpen] = useState(false);
  const notes = answer.pdfSlides ?? [], exams = answer.jokboPdfSlides ?? [];
  const examFirst = exams.some(s => s.primary);
  const exam = exams.length ? <JokboSlides slides={exams} /> : null;
  return (
    <details className="wn-evidence" onToggle={ev => setOpen(ev.currentTarget.open)}>
      <summary>
        <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="m4 6 4 4 4-4" /></svg>
        근거 슬라이드<b>{count}</b>
      </summary>
      {open ? (
        <div className="wn-evidence-body">
          <Suspense fallback={<p role="status">불러오는 중…</p>}>
            {examFirst && exam}
            {notes.length ? <PdfSlides slides={notes} focusKnown={!!answer.slideFocusKnown} statusKnown={!!answer.evidenceStatus} /> : null}
            {!examFirst && exam}
          </Suspense>
        </div>
      ) : null}
    </details>
  );
}
