import { lazy, Suspense, useCallback, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../api";
import { useBankLink } from "../bank/bankBridge";
import { bumpPreviewVersion, usePreviewLink } from "../bridge/previewBridge";
import { previewProviders, type PreviewProvider } from "../types/lectures";
import { BlockPreviewBatch } from "./BlockPreviewBatch";
import { CalendarGrid } from "./CalendarGrid";
import { EventChip } from "./EventChip";
import { displayInfo } from "./kinds";
import { useCalendarTimetable } from "./useCalendarTimetable";
import { useMe } from "../useMe";
import {
  addDays,
  calendarRange,
  startOfWeek,
  studyDayKey,
  toDateKey,
  toCalendarEntries,
  weekDayLabels,
  type CalendarEntry,
  type CalendarMode,
} from "./entries";

const EventPanel = lazy(() => import("./EventPanel").then(m => ({ default: m.EventPanel })));

/**
 * 캘린더가 홈이다.
 *
 * 시간표만으로 완성된 화면이고, 파이프라인 산출물은 나중에 점으로 붙는다.
 * 그래서 첫 배포에 강의 자료가 하나도 없어도 쓸모가 있다.
 */
export function CalendarPage() {
  const [params, setParams] = useSearchParams();
  // 주간만 보여 준다(2026-11-07 사용자 지시: 월간·주/월 전환 없음, 날짜 줄 양끝 화살표로 넘긴다).
  // 「오늘」 버튼은 2026-12-08 사용자 「조금 불편한 거 같아」로 머리 오른쪽에 되살렸다.
  const mode: CalendarMode = "week";
  const savedDate = params.get("date") ?? "";
  const parsedDate = /^\d{4}-\d{2}-\d{2}$/.test(savedDate) ? new Date(`${savedDate}T12:00:00`) : new Date();
  const anchorDate = Number.isNaN(parsedDate.getTime()) ? new Date() : parsedDate;
  // 회독·학습률은 늘 보인다(2026-11 개편, 토글 없음). 첫 화면 요청은 그대로 두고 그린 뒤 이어 받는다.
  const showLearning = true;
  const range = calendarRange(anchorDate, mode);
  const { events, error, learningError, learningLoading, reload } = useCalendarTimetable(range.start, range.end, showLearning);
  // 방문 기록에 날짜·보기·열린 패널을 남겨 퀴즈에서 뒤로 와도 같은 자리로 돌아온다.
  function remember(name: string, value: string | null) {
    setParams(current => {
      const next = new URLSearchParams(current);
      if (value === null) next.delete(name);
      else next.set(name, value);
      return next;
    }, { replace: true });
  }
  const setAnchorDate = (value: Date) => remember("date", toDateKey(value));
  const setOpened = (value: CalendarEntry | null) => remember("event", value?.id ?? null);
  // 덱 모아받기 보기는 관리자에게도 없앴다(2026-11-07 사용자 지시). 강의 패널 「관리자」의 블럭 덱 받기는 남는다.

  /**
   * 확장이 만들어 준 예습 링크를 받아 저장한다. 종류에 따라 주인이 다르다.
   *
   *   chatgpt(`/c/`)       → 내 개인 링크. 누구나 저장된다
   *   chatgpt_share(`/share/`) → 반 공통 기본 링크. **관리자만** 성공한다
   *
   * 공유는 기본 링크를 만들 때만 생기므로(확장이 개인 모드에서는 감시를 안 건다)
   * 두 번째 갈래가 개인 예습으로 도는 일은 없다. 그래도 일반 사용자가 어쩌다
   * 보내게 되면 403을 받고 조용히 지나간다 — 대화 자체는 이미 열렸으므로 그
   * 사람에게는 아무것도 실패하지 않았다.
   */
  // Quiz Bank 답 본문도 같은 자리에서 받는다(관리자). 확장이 이 탭으로 밀어 준다.
  useBankLink();
  usePreviewLink(
    useCallback(async ({ lectureId, kind, url }) => {
      const [subject, runId] = lectureId.split("/");
      if (!subject || !runId) return;
      const path = `${encodeURIComponent(subject)}/${encodeURIComponent(runId)}`;
      const shared = kind.endsWith("_share");
      const review = kind.endsWith("_review");
      const provider = (shared ? kind.slice(0, -6) : review ? kind.slice(0, -7) : kind) as PreviewProvider;
      if (!previewProviders.includes(provider)) return;
      if (shared) {
        await api(`/api/admin/lectures/${path}/preview`, {
          method: "PUT",
          body: JSON.stringify({ provider, shareUrl: url }),
        });
      } else {
        await api(`/api/lectures/${path}/${review ? "my-review" : "my-preview"}`, {
          method: "PUT",
          body: JSON.stringify({ provider, conversationUrl: url }),
        });
      }
      // 칸의 점(marks)과 열려 있는 패널을 둘 다 갱신한다. 시간표만 다시 부르면
      // 패널은 자기가 부른 강의 상세를 그대로 들고 있어서 안 바뀐다.
      bumpPreviewVersion();
      reload();
    }, [reload]),
  );

  const entries = useMemo(() => toCalendarEntries(events ?? []), [events]);
  const info = useMemo(() => displayInfo(events ?? []), [events]);
  const opened = entries.find(entry => entry.id === params.get("event")) ?? null;
  const isAdmin = Boolean(useMe()?.canManage);
  // 「이번 블럭 예습 링크 만들기」를 연 블럭(관리자). 연 동안은 주를 넘겨도 그 블럭을 쥔다.
  const [batchBlock, setBatchBlock] = useState("");

  const weekStart = startOfWeek(anchorDate);
  const weekEnd = addDays(weekStart, 4);
  const span = `${weekStart.getMonth() + 1}.${weekStart.getDate()} – ${weekEnd.getMonth() + 1}.${weekEnd.getDate()}`;

  // 머리 줄의 하루는 한국시간 새벽 4시에 바뀐다(2026-11-10 사용자 지시, 학습일과 같은 기준).
  const todayKey = studyDayKey(new Date());
  const onThisWeek = toDateKey(weekStart) === toDateKey(startOfWeek(new Date()));
  const exam = nextExam(entries, events ?? [], todayKey);

  function step(direction: -1 | 1) {
    setAnchorDate(addDays(anchorDate, 7 * direction));
  }

  if (error && !events) return <p className="notice is-error" role="alert">{error}{" "}<button onClick={reload}>다시 시도</button></p>;
  if (!events) return <p className="notice">시간표를 불러오는 중…</p>;

  return (
    /* 패널이 열리면 캘린더가 왼쪽으로 좁아진다. 덮지 않으므로 패널을 연 채로
       다른 칸을 눌러 갈아탈 수 있다. */
    <div className={`calendar-page ${opened ? "is-split" : ""}`}>
      <div className="calendar-main">
        <header className="calendar-head">
          <h1>
            <span className="calendar-title">{blockWeek(entries, info, weekStart) || span}</span>
            {exam ? <span className="calendar-dday" title={`${exam.label} · ${exam.dateLabel}`}>
              {/* 다른 블럭의 주를 보고 있으면 어느 시험의 D-day인지 적는다 — 안 적으면 보고 있는 주의 시험처럼 읽힌다(2026-12-06-panel-names-guide). */}
              {examElsewhere(exam.entry, info, weekBlock(entries, info, weekStart)) ? <small>{exam.entry.title}</small> : null}
              {exam.days === 0 ? "D-day" : `D-${exam.days}`}</span> : null}
          </h1>
          {isAdmin && (batchBlock || weekBlock(entries, info, weekStart)) ? (
            <button type="button" className="block-preview-open" aria-expanded={Boolean(batchBlock)}
              title="이 블럭의 예습 기본 링크를 60초 간격으로 자동전송 (관리자)"
              onClick={() => setBatchBlock(open => open ? "" : weekBlock(entries, info, weekStart))}>
              블럭 예습 링크
            </button>
          ) : null}
          {/* 머리 오른쪽의 내일 예습·오늘 복습 칸은 뺐다(2026-12-08 사용자). 그 자리에 오늘로 돌아오는 단추. */}
          <button type="button" className="pill-button calendar-today" disabled={onThisWeek}
            onClick={() => remember("date", null)}>오늘</button>
        </header>
        {isAdmin && batchBlock ? (
          <BlockPreviewBatch key={batchBlock} block={batchBlock} entries={entries} info={info} todayKey={todayKey}
            onClose={() => setBatchBlock("")} />
        ) : null}
        {learningLoading ? <span className="sr-only" role="status">표시된 기간의 학습률을 불러오는 중…</span> : null}
        {error || learningError ? <p className="notice is-error" role="alert">{error || learningError}{" "}<button onClick={reload}>다시 시도</button></p> : null}

        <CalendarGrid
          mode={mode}
          anchorDate={anchorDate}
          entries={entries}
          renderEntry={(entry, compact) => (
            <EventChip
              key={entry.id}
              entry={entry}
              info={info.get(entry.id)}
              compact={compact}
              onOpen={setOpened}
              active={opened?.id === entry.id}
              showLearning={showLearning}
            />
          )}
          onStep={step}
        />

        <div className="calendar-legend">
          <span><i className="legend-swatch is-lecture" /> 강의·실습·TBL·CBL</span>
          <span><i className="legend-swatch is-exam" /> 시험</span>
          <span className="legend-sep" />
          <span><span className="readline"><i className="rl-pre is-on" /></span> 예습 퀴즈 완료</span>
          <span><span className="readline"><i className="rl-pre" /></span> 미완료</span>
          <span className="legend-meter"><span className="meter"><span style={{ width: "25%" }} /></span> 복습 학습률</span>
        </div>
      </div>

      {/* key로 칸이 바뀔 때 패널 안의 상태(고른 강의·불러온 자료)를 갈아 끼운다. */}
      {opened ? (
        <Suspense fallback={<aside className="event-panel"><p role="status">강의 자료를 불러오는 중…</p><button onClick={() => setOpened(null)}>닫기</button></aside>}><EventPanel
          key={opened.id}
          entry={opened}
          info={info.get(opened.id)}
          onClose={() => setOpened(null)}
        /></Suspense>
      ) : null}

    </div>
  );
}

/** 그 주에 가장 많이 든 블럭. */
function weekBlock(entries: CalendarEntry[], info: ReturnType<typeof displayInfo>, weekStart: Date) {
  const startKey = toDateKey(weekStart);
  const endKey = toDateKey(addDays(weekStart, 4));
  const counts = new Map<string, number>();
  for (const e of entries) {
    const block = info.get(e.id)?.block;
    if (block && e.date >= startKey && e.date <= endKey) counts.set(block, (counts.get(block) ?? 0) + 1);
  }
  return [...counts.entries()].sort((a, b) => b[1] - a[1])[0]?.[0] ?? "";
}

/** 그 주에 가장 많이 든 블럭과 블럭 안의 주차(「감염과 면역 1차 1주차」). */
function blockWeek(entries: CalendarEntry[], info: ReturnType<typeof displayInfo>, weekStart: Date) {
  const block = weekBlock(entries, info, weekStart);
  if (!block) return "";
  const first = entries.find(e => info.get(e.id)?.block === block);
  if (!first) return block;
  const firstWeek = startOfWeek(new Date(`${first.date}T12:00:00`));
  const n = Math.round((weekStart.getTime() - firstWeek.getTime()) / (7 * 86_400_000)) + 1;
  return `${block} ${n}주차`;
}

/** 다음 시험이 지금 보고 있는 주의 블럭 것이 아닌가. 어느 한쪽 블럭을 모르면 아니라고 본다(이름을 덧붙이지 않는다). */
export function examElsewhere(exam: CalendarEntry, info: ReturnType<typeof displayInfo>, shownBlock: string) {
  const examBlock = info.get(exam.id)?.block || exam.course;
  return Boolean(shownBlock && examBlock && shownBlock !== examBlock);
}

/** 오늘 이후 가장 가까운 시험. 세부에 「(1차)」가 있으면 「1차 시험」. */
export function nextExam(entries: CalendarEntry[], events: { id: string; details: string }[], todayKey: string) {
  const entry = entries.find(e => e.category === "exam" && e.date >= todayKey);
  if (!entry) return null;
  const date = new Date(`${entry.date}T12:00:00`);
  const today = new Date(`${todayKey}T12:00:00`);
  const days = Math.round((date.getTime() - today.getTime()) / 86_400_000);
  const raw = events.find(e => e.id === entry.id)?.details ?? entry.detail;
  const order = `${entry.title} ${raw}`.match(/(\d+)\s*차/);
  const day = weekDayLabels[(date.getDay() + 6) % 7] ?? "";
  return {
    entry,
    days,
    label: order ? `${order[1]}차 시험` : "시험",
    dateLabel: `${date.getMonth() + 1}월 ${date.getDate()}일${day ? ` (${day})` : ""}`,
  };
}
