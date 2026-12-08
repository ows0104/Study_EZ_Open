import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { lectureRows } from "../bank/StudyOverview";
import { currentStudyBlock } from "../bank/studyBlocks";
import { rootRate, useRootSummaries } from "../bank/useRootCatalog";
import { nextExam } from "../calendar/CalendarPage";
import { studyDayKey, toCalendarEntries } from "../calendar/entries";
import { displayInfo } from "../calendar/kinds";
import { useCalendarTimetable } from "../calendar/useCalendarTimetable";
import { jokboHref } from "../links";
import { Icon } from "../shell/icons";
import type { JokboSummary } from "../types/jokbo";
import { PLAN_GROUPS, isLateReview, jokboRows, mergeDay, needRows, previewRows, reviewPlan, type PlanGroupId, type PlanItem } from "./plan";
import { useFlagPreference } from "../preferences";
import { useRemovedPlans } from "./removed";
import "./today.css";

/**
 * 「오늘」: 플래너형 할 일 목록(2026-12-08-today-planner, 처음은 2026-12-06-today-home).
 *
 * 묶음 넷(예습 · 복습퀴즈 · 미열람 족보 · 복습 필요) 아래에 강의가 하위 항목으로 선다. 줄을 누르면 그 퀴즈가 풀던 자리에서
 * 이어진다(단추를 따로 두지 않는다). 끝난 줄은 취소선으로 남고, ×로 뺀 줄은 다시 넣을 때까지 빠져 있다(계정 저장).
 * 보이는 것은 강의명·교수·숫자 하나뿐이다 — 날짜·강의 수·남은 수·설명 문장을 두지 않는다(사용자 2026-12-08).
 * 숫자는 강의 목록과 같은 값을 읽는다. 족보만 「같은 교수 문제 중 푼 수」를 요약에 덧붙여 받는다.
 */
export function TodayPage() {
  // 「다시 시도」: 카드 수 요청은 60초 캐시라 화면을 다시 세워 새로 묻는다.
  const [attempt, setAttempt] = useState(0);
  return <TodayBody key={attempt} onRetry={() => setAttempt(n => n + 1)} />;
}

const lecturePath = (prefix: string, l: { subject: string; runId: string }) =>
  `/${prefix}/${encodeURIComponent(l.subject)}/${encodeURIComponent(l.runId)}`;
const count = (value: number) => value.toLocaleString("ko-KR");
const DAY_KEY = "studyez-today-plan";

/** 오늘 뜬 줄(끝난 줄을 취소선으로 남기려고 이 브라우저에 둔다). 날이 바뀌면 버린다. */
function readDay(day: string): PlanItem[] {
  try {
    const got = JSON.parse(localStorage.getItem(DAY_KEY) ?? "null") as { day?: string; items?: PlanItem[] } | null;
    return got?.day === day && Array.isArray(got.items) ? got.items : [];
  } catch { return []; }
}

function TodayBody({ onRetry }: { onRetry: () => void }) {
  const now = new Date();
  const todayKey = studyDayKey(now);
  const tomorrowKey = studyDayKey(new Date(now.getTime() + 86_400_000));
  // 목록은 미리 띄운 시간표를 받고, 오늘·내일 칸만 학습 집계(예습 진행)를 덧붙인다.
  const { events, error, learningError, reload } = useCalendarTimetable(todayKey, tomorrowKey, true);
  const [closed, setClosed] = useState<Set<string>>(() => new Set());
  const [showRemoved, setShowRemoved] = useState(false);
  // 「밀린 할 일」 단을 접어 둔 것은 계정에 남긴다.
  const [lateClosed, setLateClosed] = useFlagPreference("studyez-today-late-closed");
  const { isRemoved, setRemoved } = useRemovedPlans();

  useEffect(() => {
    const previous = document.title;
    document.title = "오늘 · Study_EZ";
    return () => { document.title = previous; };
  }, []);

  const entries = useMemo(() => toCalendarEntries(events ?? []), [events]);
  const info = useMemo(() => displayInfo(events ?? []), [events]);
  const exam = nextExam(entries, events ?? [], todayKey);
  const preview = useMemo(() => previewRows(entries, info, tomorrowKey), [entries, info, tomorrowKey]);

  // 이번 블럭의 숨기지 않은 강의. 지나간 블럭은 일감이 아니다.
  const hidden = useHiddenLectures();
  const block = useMemo(() => currentStudyBlock(events ?? []), [events]);
  const lectures = useMemo(() => lectureRows(events ?? []).filter(l => l.course === block
    && !hidden.has(l.key) && !(l.eventKey && hidden.has(l.eventKey))), [events, block, hidden]);
  const { rates, progress, loaded } = useRootSummaries(lectures.flatMap(l => l.mainQuiz ? [l.key] : []));
  const review = useMemo(() => reviewPlan(lectures, progress, todayKey), [lectures, progress, todayKey]);
  const reviewReady = Boolean(events) && (review.opened === 0 || (loaded && !review.failed));
  const jokbo = useBlockJokbo(lectures.flatMap(l => l.eventKey ? [l.eventKey.slice("event:".length)] : []));

  const pending = useMemo(() => {
    const professor = new Map(lectures.map(l => [l.key, l.professor ?? ""]));
    const cards = [...review.first, ...review.later].map((row): PlanItem => ({ id: `review:${row.key}`, group: "review", title: row.title,
      professor: professor.get(row.key) ?? "", count: count(row.fresh + row.due), unit: "카드", to: lecturePath("mainquiz", row), done: false,
      late: isLateReview(row, todayKey) }));
    const busy = new Set([...review.first, ...review.later].map(row => row.key));
    const rateOf = new Map(lectures.map(l => [l.key, l.mainQuiz ? rootRate(rates.get(l.key)) : null]));
    const late = [...jokboRows(lectures, jokbo.summaries, todayKey, jokboHref), ...needRows(lectures, rateOf, busy, l => lecturePath("mainquiz", l))];
    return { busy, items: [...cards, ...late.map(item => ({ ...item, late: true }))] };
  }, [lectures, review, rates, jokbo.summaries, todayKey]);
  const ready = useMemo(() => new Set<PlanGroupId>([...(reviewReady ? ["review", "need"] as const : []),
    ...(events && jokbo.loaded ? ["jokbo"] as const : [])]), [reviewReady, events, jokbo.loaded]);
  const merged = useMemo(() => mergeDay(readDay(todayKey), pending.items, ready), [todayKey, pending.items, ready]);
  useEffect(() => {
    try { localStorage.setItem(DAY_KEY, JSON.stringify({ day: todayKey, items: merged.save })); } catch { /* 이번 화면에서만 */ }
  }, [todayKey, merged.save]);

  if (error && !events) return <p className="notice is-error" role="alert">{error}{" "}<button onClick={reload}>다시 시도</button></p>;
  if (!events) return <p className="notice">오늘 할 일을 불러오는 중…</p>;

  // 예습 줄은 끝난 것도 시간표가 알려 준다. 나머지는 오늘 뜬 줄과 견줘 끝난 줄을 남긴다.
  const all: PlanItem[] = [
    ...preview.rows.map((row): PlanItem => ({ id: `pre:${row.key}`, group: "pre", title: row.title, professor: row.professor,
      count: `${count(row.answered)}/${count(row.total)}`, unit: "문제", to: lecturePath("prequiz", row), done: row.done })),
    // 「복습 필요」에 있던 강의에 오늘 풀 카드가 생기면 복습퀴즈로 옮겨 간 것이지 끝난 것이 아니다.
    ...merged.items.filter(item => !(item.group === "need" && item.done && pending.busy.has(item.id.slice("need:".length)))),
  ];
  // 왼쪽은 오늘 할 일, 오른쪽은 밀린 할 일(사용자 2026-12-09). 복습퀴즈는 양쪽에 설 수 있어 묶음 이름표(id)를 단마다 달리 둔다.
  type Column = { id: string; tone: PlanGroupId; title: string; items: PlanItem[] };
  const column = (late: boolean): Column[] => PLAN_GROUPS.map(group => ({ id: late && group.id === "review" ? "late-review" : group.id, tone: group.id,
    title: group.title, items: all.filter(item => item.group === group.id && Boolean(item.late) === late) })).filter(group => group.items.length);
  const visible = (groups: Column[]) => groups.filter(group => !isRemoved(group.id))
    .map(group => ({ ...group, items: group.items.filter(item => !isRemoved(item.id)) })).filter(group => group.items.length);
  const leftOf = (groups: Column[]) => groups.reduce((sum, group) => sum + group.items.filter(item => !item.done).length, 0);
  const every = [...column(false), ...column(true)];
  const today = visible(column(false));
  const late = visible(column(true));
  const removed = every.flatMap(group => isRemoved(group.id) ? [{ id: group.id, title: group.title, group: "" }]
    : group.items.filter(item => isRemoved(item.id)).map(item => ({ id: item.id, title: item.title, group: group.title })));
  const left = leftOf(today);
  const loading = preview.loading || ready.size < 3;
  const flip = (id: string) => setClosed(prev => { const next = new Set(prev); if (!next.delete(id)) next.add(id); return next; });

  const list = (groups: Column[]) => (
    <ul className="today-list">
      {groups.map(group => {
        const open = !closed.has(group.id);
        return (
          <li key={group.id} className={`today-task is-${group.tone}${group.items.every(item => item.done) ? " is-done" : ""}`}>
            <div className="today-task-row">
              <button type="button" className="today-task-toggle" aria-expanded={open} onClick={() => flip(group.id)}>
                <span className="today-box" aria-hidden="true"><Icon.check /></span>
                <span className="today-title">{group.title}</span>
              </button>
              <button type="button" className="today-remove" aria-label={`${group.title} 빼기`} title="빼기" onClick={() => setRemoved(group.id, true)}><Icon.x /></button>
              <button type="button" className={`today-chevron is-link${open ? " is-open" : ""}`} aria-label={`${group.title} ${open ? "접기" : "펼치기"}`}
                onClick={() => flip(group.id)}><Chevron /></button>
            </div>
            {open ? (
              <ul className="today-subs">
                {group.items.map(item => (
                  <li key={item.id} className={`today-sub${item.done ? " is-done" : ""}`}>
                    <span className="today-box" role="img" aria-label={item.done ? "완료" : "남음"}><Icon.check /></span>
                    <Link className="today-sub-link" to={item.to}>
                      <span className="today-title">{item.title}</span>
                      <span className="today-prof">{item.professor}</span>
                      <span className="today-num"><b>{item.count}</b><i>{item.unit}</i></span>
                    </Link>
                    <button type="button" className="today-remove" aria-label={`${item.title} 빼기`} title="빼기" onClick={() => setRemoved(item.id, true)}><Icon.x /></button>
                    {/* 화살표도 줄과 같은 곳으로 간다(사용자 2026-12-09 「화살표를 눌러서 진입이 되게」). 끝난 줄은 자리만 남긴다. */}
                    {item.done ? <span className="today-chevron" aria-hidden="true" />
                      : <Link className="today-chevron is-link" to={item.to} aria-label={`${item.title} 열기`}><Chevron /></Link>}
                  </li>
                ))}
              </ul>
            ) : null}
          </li>
        );
      })}
    </ul>
  );

  return (
    <div className={`today-page${late.length ? " has-late" : ""}`}>
      <section className="today-col" aria-label="오늘 할 일">
        <header className="today-head">
          <h1>오늘 할 일</h1>
          <span className="today-count" aria-label={`남은 일 ${left}`}>{loading && !left ? "…" : left}</span>
          {exam ? <p className="today-exam">{exam.entry.title} <b>{exam.days === 0 ? "D-day" : `D-${exam.days}`}</b></p> : null}
        </header>

        {learningError ? <p className="notice is-error" role="alert">예습 진행을 불러오지 못했습니다. <button onClick={reload}>다시 시도</button></p> : null}
        {loaded && review.failed ? <p className="notice is-error" role="alert">카드 수를 불러오지 못했습니다. <button onClick={onRetry}>다시 시도</button></p> : null}

        {list(today)}

        {removed.length ? (
          <div className="today-removed">
            <button type="button" className="today-removed-head" aria-expanded={showRemoved} onClick={() => setShowRemoved(v => !v)}>
              뺀 계획<b>{removed.length}</b>
              <span className={`today-chevron${showRemoved ? " is-open" : ""}`} aria-hidden="true"><Chevron /></span>
            </button>
            {showRemoved ? (
              <ul>
                {removed.map(row => (
                  <li key={row.id}>
                    <span className="today-title">{row.title}</span>
                    <span className="today-prof">{row.group}</span>
                    <button type="button" className="today-restore" onClick={() => setRemoved(row.id, false)}>다시 넣기</button>
                  </li>
                ))}
              </ul>
            ) : null}
          </div>
        ) : null}
      </section>

      {/* 두 단 사이의 손잡이: 펴져 있으면 >(오른쪽으로 접기), 접혀 있으면 <(펴기). 사용자 2026-12-09. */}
      {late.length ? (
        <button type="button" className={`today-split${lateClosed ? " is-closed" : ""}`} aria-expanded={!lateClosed}
          aria-label={lateClosed ? "밀린 할 일 펼치기" : "밀린 할 일 접기"} title={lateClosed ? "밀린 할 일 펼치기" : "밀린 할 일 접기"}
          onClick={() => setLateClosed(!lateClosed)}><span><Chevron /></span></button>
      ) : null}
      {late.length && !lateClosed ? (
        <section className="today-col is-late" aria-label="밀린 할 일">
          <header className="today-head today-late-head">
            <h2>밀린 할 일</h2>
            <span className="today-count" aria-label={`밀린 일 ${leftOf(late)}`}>{leftOf(late)}</span>
          </header>
          {list(late)}
        </section>
      ) : null}
    </div>
  );
}

const Chevron = () => <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><path d="M6 3.5L10.5 8 6 12.5" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" /></svg>;

/** 강의 목록에서 숨긴 강의(계정 설정). 못 읽으면 숨김 없이 그린다. */
function useHiddenLectures() {
  const [hidden, setHidden] = useState<Set<string>>(() => new Set());
  useEffect(() => {
    let live = true;
    api<{ keys: string[] }>("/api/me/study-hidden")
      .then(got => { if (live) setHidden(new Set(got.keys)); }).catch(() => { /* 숨김 없이 */ });
    return () => { live = false; };
  }, []);
  return hidden;
}

/** 이 블럭 칸들의 족보 요약(칸 id → 같은 교수 문제 수·푼 수). 강의 목록의 족보 체크와 같은 요청이다. 풀고 돌아오면 다시 읽는다. */
function useBlockJokbo(eventIds: string[]) {
  const signature = [...new Set(eventIds)].sort().join(",");
  const [found, setFound] = useState<{ signature: string; summaries: Map<string, JokboSummary> } | null>(null);
  useEffect(() => {
    const ids = signature ? signature.split(",") : [];
    if (!ids.length) return;
    let live = true;
    const read = async () => {
      const summaries = new Map<string, JokboSummary>();
      for (let i = 0; i < ids.length; i += 200) {
        const part = await api<{ summaries: JokboSummary[] }>("/api/jokbo/summaries",
          { method: "POST", body: JSON.stringify({ eventIds: ids.slice(i, i + 200) }) }).catch(() => ({ summaries: [] }));
        for (const summary of part.summaries) summaries.set(summary.eventId, summary);
      }
      if (live) setFound({ signature, summaries });
    };
    void read();
    const refresh = () => void read();
    window.addEventListener("focus", refresh);
    return () => { live = false; window.removeEventListener("focus", refresh); };
  }, [signature]);
  return found?.signature === signature ? { summaries: found.summaries, loaded: true } : { summaries: NO_JOKBO, loaded: !signature };
}
const NO_JOKBO = new Map<string, JokboSummary>();
