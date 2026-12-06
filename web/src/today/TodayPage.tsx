import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { lectureRows } from "../bank/StudyOverview";
import { jokboMixHref, mixHref } from "../bank/mixLinks";
import { currentStudyBlock } from "../bank/studyBlocks";
import { useRootSummaries } from "../bank/useRootCatalog";
import { nextExam } from "../calendar/CalendarPage";
import { studyDayKey, toCalendarEntries } from "../calendar/entries";
import { displayInfo } from "../calendar/kinds";
import { useCalendarTimetable } from "../calendar/useCalendarTimetable";
import { MIX_RUN, RUN_STATE, readRun, runPosition, syncRun } from "../jokbo/resume";
import "../jokbo/runSync"; // 다른 기기에서 풀던 판을 서버에서 읽는다
import { useFlagPreference } from "../preferences";
import { Icon } from "../shell/icons";
import type { JokboSummary } from "../types/jokbo";
import { dayLabel, lectureDay, previewRows, reviewPlan } from "./plan";
import { CALENDAR_PATH, useStartScreen } from "./startScreen";
import "./today.css";

/**
 * 「오늘」(2026-12-06-today-home): 오늘 할 일을 예습 → 복습 → 족보 순서로, 한 줄에 단추 하나
 * (예습 줄만 둘 — 예습 대화와 예습 퀴즈는 둘 다 해야 해서 나란히 선다, 같은 날 사용자).
 *
 * 받은 피드백이 「어떻게 시작해야 하는지 모르겠다 · 할 일과 순서가 안 보인다」였다. 그래서 이 화면은
 * **다음 할 일 하나만 강조하고**, 보조 기능(개인 대화·링크·덱·회독·메모)과 학습률·%p·카드 단계 막대를 두지 않는다.
 * 숫자는 강의 수·문제 수·카드 수뿐이고 캘린더 머리·강의 목록과 같은 값을 읽는다. 서버에 새로 묻는 것은 없다.
 */
export function TodayPage() {
  // 「다시 시도」: 카드 수 요청은 60초 캐시라 화면을 다시 세워 새로 묻는다.
  const [attempt, setAttempt] = useState(0);
  return <TodayBody key={attempt} onRetry={() => setAttempt(n => n + 1)} />;
}

const lecturePath = (prefix: string, l: { subject: string; runId: string }) =>
  `/${prefix}/${encodeURIComponent(l.subject)}/${encodeURIComponent(l.runId)}`;
const count = (value: number) => value.toLocaleString("ko-KR");

type Action = { id: string; to: string; label: string; state?: unknown };

function TodayBody({ onRetry }: { onRetry: () => void }) {
  const now = new Date();
  const todayKey = studyDayKey(now);
  const tomorrowKey = studyDayKey(new Date(now.getTime() + 86_400_000));
  // 목록은 미리 띄운 시간표를 받고, 오늘·내일 칸만 학습 집계(예습 진행)를 덧붙인다.
  const { events, error, learningError, reload } = useCalendarTimetable(todayKey, tomorrowKey, true);
  const [flowClosed, closeFlow] = useFlagPreference("studyez-today-flow-closed");
  const [start, setStart] = useStartScreen();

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
  const { progress, loaded } = useRootSummaries(lectures.flatMap(l => l.mainQuiz ? [l.key] : []));
  const review = useMemo(() => reviewPlan(lectures, progress, todayKey), [lectures, progress, todayKey]);
  const reviewLoading = review.opened > 0 && !loaded;

  const jokbo = useBlockJokbo(lectures.flatMap(l => l.eventKey ? [l.eventKey.slice("event:".length)] : []));
  const run = useJokboRun();

  if (error && !events) return <p className="notice is-error" role="alert">{error}{" "}<button onClick={reload}>다시 시도</button></p>;
  if (!events) return <p className="notice">오늘 할 일을 불러오는 중…</p>;

  // 위에서부터 첫 번째 안 끝난 줄 하나만 강조한다.
  const actions: Action[] = [];
  for (const row of preview.rows) if (!row.done)
    actions.push({ id: `pre:${row.key}`, to: lecturePath("prequiz", row), label: row.answered > 0 ? "이어 풀기" : "예습 퀴즈" });
  if (!reviewLoading && !review.failed) {
    for (const row of review.first) actions.push({ id: `new:${row.key}`, to: lecturePath("mainquiz", row), label: "시작" });
    if (review.later.length === 1) actions.push({ id: "later", to: lecturePath("mainquiz", review.later[0]), label: "복습 시작" });
    else if (review.later.length > 1) actions.push({ id: "later", to: mixHref(review.later), label: "모아서 풀기" });
  }
  const position = run ? runPosition(run) : null;
  if (run) actions.push({ id: "jokbo-run", to: jokboMixHref(run.eventIds), label: "이어 풀기", state: { [RUN_STATE]: true } });
  if (jokbo.count > 0) actions.push({ id: "jokbo-pick", to: "/study", label: "강의 고르기" });
  const nextId = actions[0]?.id;
  const go = (id: string) => {
    const action = actions.find(a => a.id === id);
    return action ? <Link className={`today-go${id === nextId ? " is-next" : ""}`} to={action.to} state={action.state}>{action.label}</Link> : null;
  };

  const previewDone = preview.rows.filter(r => r.done).length;
  const allDone = !preview.loading && !reviewLoading && !review.failed
    && preview.rows.every(r => r.done) && !review.first.length && !review.later.length
    && (preview.rows.length > 0 || review.opened > 0);

  return (
    <div className="today-page">
      <header className="page-head">
        <div>
          <h1>오늘 할 일</h1>
          <p className="page-sub">{dayLabel(todayKey)}</p>
        </div>
        {exam ? <p className="today-exam">{exam.entry.title} <b>{exam.days === 0 ? "D-day" : `D-${exam.days}`}</b></p> : null}
      </header>

      {flowClosed ? null : (
        <p className="today-flow">
          <span>전날 예습</span><i aria-hidden="true">→</i><span>수업</span><i aria-hidden="true">→</i>
          <span>그날부터 복습</span><i aria-hidden="true">→</i><span>시험 전 족보</span>
          <small>위에서부터 차례로 하면 됩니다.</small>
          <button type="button" className="is-quiet today-flow-close" aria-label="안내 닫기" onClick={() => closeFlow(true)}><Icon.x /></button>
        </p>
      )}
      {learningError ? <p className="notice is-error" role="alert">예습 진행을 불러오지 못했습니다. <button onClick={reload}>다시 시도</button></p> : null}
      {allDone ? <p className="today-alldone"><Icon.check /> 오늘 남은 예습과 복습이 없습니다.</p> : null}

      <Step number={1} title="내일 수업 예습"
        summary={preview.loading ? "…" : preview.rows.length ? `${preview.rows.length}강의 중 ${previewDone}강의 끝` : ""}>
        {preview.loading && !preview.rows.length ? <Empty>불러오는 중…</Empty>
          : !preview.lectures ? <Empty>내일은 수업이 없습니다.</Empty>
          : !preview.rows.length ? <Empty>내일 강의의 예습 퀴즈가 아직 올라오지 않았습니다.</Empty>
          : preview.rows.map(row => (
            /* 교수·문제 수는 제목 줄에 붙이고 아랫줄을 없앤다 — 줄이 낮아져 여러 강의가 한눈에 든다(2026-12-06 사용자).
               예습 대화는 예습 퀴즈 왼쪽의 단추다. 강의 패널을 열어 거기서 읽는다(대화 주소는 강의 상세에만 있다). */
            <Row key={row.key} title={row.title} done={row.done} next={`pre:${row.key}` === nextId}
              meta={[row.professor, row.total > 0 ? (row.answered > 0 ? `${count(row.total)}문제 중 ${count(row.answered)}문제` : `${count(row.total)}문제`) : ""]
                .filter(Boolean).join(" · ")}>
              <span className="today-row-actions">
                {row.hasConversation
                  ? <Link className="today-go" to={`${CALENDAR_PATH}?date=${row.date}&event=${encodeURIComponent(row.eventId)}`}>예습 대화</Link> : null}
                {go(`pre:${row.key}`)}
              </span>
            </Row>
          ))}
      </Step>

      <Step number={2} title="오늘 복습"
        summary={!review.opened || review.failed ? "" : reviewLoading ? "…" : `새 카드 ${count(review.fresh)}장 · 복습 ${count(review.due)}장`}>
        {!review.opened ? <Empty>아직 열린 문제가 없습니다. 수업이 끝나고 올해 필기로 만든 문제가 공개되면 여기에 뜹니다.</Empty>
          : reviewLoading ? <Empty>불러오는 중…</Empty>
          : review.failed ? <Empty>카드 수를 불러오지 못했습니다. <button onClick={onRetry}>다시 시도</button></Empty>
          : !review.first.length && !review.later.length ? <Row title="오늘 풀 카드가 없습니다" done sub="새 카드도 복습할 카드도 남아 있지 않습니다." />
          : <>
            {review.first.map(row => (
              <Row key={row.key} title={row.title} next={`new:${row.key}` === nextId}
                sub={`${lectureDay(row.date, todayKey)} · 새 카드 ${count(row.fresh)}장${row.due ? ` · 복습 ${count(row.due)}장` : ""}`}>
                {go(`new:${row.key}`)}
              </Row>
            ))}
            {review.later.length === 1 ? (
              <Row title={review.later[0].title} next={nextId === "later"} sub={`복습 ${count(review.later[0].due)}장`}>{go("later")}</Row>
            ) : review.later.length > 1 ? (
              <Row title="지난 강의 복습" next={nextId === "later"}
                sub={`${review.later.length}강의 · ${count(review.later.reduce((sum, row) => sum + row.due, 0))}장`}>{go("later")}</Row>
            ) : null}
          </>}
        {review.closedToday > 0 ? <p className="today-note">오늘 수업 {review.closedToday}강의는 문제가 아직 열리지 않았습니다.</p> : null}
      </Step>

      <Step number={3} title="족보" summary={jokbo.count > 0 ? `이번 블럭 ${jokbo.count}강의` : ""}>
        {run && position ? (
          <Row title="풀던 족보" next={nextId === "jokbo-run"} sub={`${count(position.total)}문제 중 ${count(position.at)}번째`}>{go("jokbo-run")}</Row>
        ) : null}
        {jokbo.count > 0 ? (
          <Row title="강의별 족보 풀기" next={nextId === "jokbo-pick"} sub="강의 목록에서 강의를 골라 풉니다.">{go("jokbo-pick")}</Row>
        ) : !run ? <Empty>{jokbo.loaded ? "이 블럭에는 아직 올라온 족보가 없습니다." : "불러오는 중…"}</Empty> : null}
      </Step>

      <footer className="today-foot">
        <Link to={CALENDAR_PATH}>이번 주 시간표 보기</Link>
        <span>
          시작 화면 <b>{start === "today" ? "오늘" : "캘린더"}</b>{" · "}
          <button type="button" className="is-quiet" onClick={() => setStart(start === "today" ? "calendar" : "today")}>
            {start === "today" ? "캘린더로 바꾸기" : "오늘로 바꾸기"}
          </button>
        </span>
      </footer>
    </div>
  );
}

function Step({ number, title, summary, children }: { number: number; title: string; summary: string; children: ReactNode }) {
  return (
    <section className="today-step" aria-label={title}>
      <h2><span className="today-step-number" aria-hidden="true">{number}</span>{title}{summary ? <small>{summary}</small> : null}</h2>
      <ul className="today-rows">{children}</ul>
    </section>
  );
}

function Row({ title, sub, meta, done = false, next = false, children }: {
  title: string; sub?: ReactNode; /** 제목 줄에 붙는 흐린 글(교수·문제 수). */ meta?: ReactNode;
  done?: boolean; next?: boolean; children?: ReactNode;
}) {
  return (
    <li className={`today-row${done ? " is-done" : ""}${next ? " is-next" : ""}`}>
      {done ? <span className="today-row-check" aria-hidden="true"><Icon.check /></span> : null}
      <div className="today-row-text"><b>{title}{meta ? <small>{meta}</small> : null}</b>{sub ? <span>{sub}</span> : null}</div>
      {done ? <span className="today-row-state">끝</span> : children}
    </li>
  );
}

const Empty = ({ children }: { children: ReactNode }) => <li className="today-empty">{children}</li>;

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

/** 이 블럭의 칸 중 족보가 있는 칸 수. 강의 목록의 족보 체크와 같은 요청이다. */
function useBlockJokbo(eventIds: string[]) {
  const signature = [...new Set(eventIds)].sort().join(",");
  const [found, setFound] = useState<{ signature: string; count: number } | null>(null);
  useEffect(() => {
    const ids = signature ? signature.split(",") : [];
    if (!ids.length) return;
    let live = true;
    void (async () => {
      let total = 0;
      for (let i = 0; i < ids.length; i += 200) {
        const part = await api<{ summaries: JokboSummary[] }>("/api/jokbo/summaries",
          { method: "POST", body: JSON.stringify({ eventIds: ids.slice(i, i + 200) }) }).catch(() => ({ summaries: [] }));
        total += part.summaries.length;
      }
      if (live) setFound({ signature, count: total });
    })();
    return () => { live = false; };
  }, [signature]);
  return found?.signature === signature ? { count: found.count, loaded: true } : { count: 0, loaded: !signature };
}

/** 끝나지 않은 족보 모아풀기 판(다른 기기에서 풀던 판 포함). 강의 목록의 「족보 이어풀기」와 같다. */
function useJokboRun() {
  const [run, setRun] = useState(() => readRun(MIX_RUN));
  useEffect(() => {
    let live = true;
    void syncRun(MIX_RUN).then(got => { if (live) setRun(got); });
    return () => { live = false; };
  }, []);
  return run;
}
