import { prequizDone, type CalendarEntry } from "../calendar/entries";
import { entryTitle, type DisplayInfo, type DisplayKind } from "../calendar/kinds";
import type { RootQuestionProgress } from "../types/rootLearning";

/**
 * 「오늘」 화면의 줄을 만드는 계산(2026-12-06-today-home). 화면과 떼어 두어 검사한다.
 * 새 숫자를 만들지 않는다 — 예습은 예전 캘린더 머리 「내일 예습」과 같은 범위, 카드 수는 강의 목록과 같은 값을 읽는다.
 */

export type PreviewRow = {
  key: string; subject: string; runId: string; title: string; professor: string;
  answered: number; total: number; done: boolean;
  /** 예습 대화·자료가 있는 칸. 있으면 캘린더의 그 강의 패널로 가는 링크를 둔다. */
  eventId: string; date: string; hasConversation: boolean;
};

/**
 * 내일 수업의 예습 줄. 예전 캘린더 머리 「내일 예습」(2026-12-08 제거)과 같은 범위다 —
 * 내일 날짜의 강의(실습 제외) 중 예습 퀴즈가 올라온 것.
 * `lectures`는 내일 강의 수(퀴즈 유무와 상관없이), `loading`은 예습 진행을 아직 못 받은 강의가 있다는 뜻.
 */
export function previewRows(entries: CalendarEntry[], info: Map<string, DisplayInfo>, tomorrowKey: string):
  { rows: PreviewRow[]; lectures: number; loading: boolean } {
  const rows: PreviewRow[] = [];
  let lectures = 0;
  let loading = false;
  for (const entry of entries) {
    if (entry.date !== tomorrowKey || info.get(entry.id)?.kind === "practice") continue;
    for (const lecture of entry.lectures) {
      lectures += 1;
      if (lecture.studyLoaded === false) { loading = true; continue; }
      if (!lecture.marks.prequiz) continue;
      const progress = lecture.prequizProgress;
      rows.push({
        key: `${lecture.subject}/${lecture.runId}`, subject: lecture.subject, runId: lecture.runId,
        title: entry.lectures.length === 1 ? entryTitle(entry).lectureName || lecture.title : lecture.title,
        professor: lecture.professors.join(" · ") || entry.professor,
        answered: progress?.answered ?? 0, total: progress?.total ?? 0, done: prequizDone(lecture),
        eventId: entry.id, date: entry.date, hasConversation: lecture.marks.preview,
      });
    }
  }
  return { rows, lectures, loading };
}

/** 강의 목록의 강의 줄에서 이 계산이 읽는 칸. */
export type ReviewLecture = {
  key: string; subject: string; runId: string; title: string; date: string;
  kind?: DisplayKind; mainQuiz?: boolean;
};

export type ReviewRow = { key: string; subject: string; runId: string; title: string; date: string; fresh: number; due: number };

export type ReviewPlan = {
  /** 안 본 카드가 남은 강의(수업 순). 강의마다 한 줄. */
  first: ReviewRow[];
  /** 안 본 카드는 없고 복습할 카드만 있는 강의. 묶어서 한 줄. */
  later: ReviewRow[];
  fresh: number; due: number;
  /** Main-Quiz가 열린 강의 수. 0이면 아직 풀 문제가 없는 블럭이다. */
  opened: number;
  /** 오늘 수업했지만 Main-Quiz가 아직 안 열린 강의 수(실습·TBL·CBL 제외). */
  closedToday: number;
  /** 열린 강의가 있는데 카드 수를 하나도 못 받았다 — 0장으로 그리지 않는다. */
  failed: boolean;
};

const isLecture = (kind?: DisplayKind) => kind !== "practice" && kind !== "tbl" && kind !== "cbl" && kind !== "video";

/**
 * 오늘 복습 줄. `lectures`는 이번 블럭의 숨기지 않은 강의, `progress`는 강의 목록과 같은 Main-Quiz 카드 수.
 * 지나간 블럭은 넣지 않는다.
 */
export function reviewPlan(lectures: ReviewLecture[], progress: Map<string, RootQuestionProgress>, todayKey: string): ReviewPlan {
  const plan: ReviewPlan = { first: [], later: [], fresh: 0, due: 0, opened: 0, closedToday: 0, failed: false };
  let counted = 0;
  for (const lecture of lectures) {
    if (!lecture.mainQuiz) {
      if (lecture.date === todayKey && lecture.runId && isLecture(lecture.kind)) plan.closedToday += 1;
      continue;
    }
    plan.opened += 1;
    const cards = progress.get(lecture.key);
    if (!cards) continue;
    counted += 1;
    const row: ReviewRow = { key: lecture.key, subject: lecture.subject, runId: lecture.runId, title: lecture.title,
      date: lecture.date, fresh: cards.newToday ?? 0, due: cards.reviewDue };
    plan.fresh += row.fresh;
    plan.due += row.due;
    if (row.fresh > 0) plan.first.push(row);
    else if (row.due > 0) plan.later.push(row);
  }
  plan.failed = plan.opened > 0 && counted === 0;
  return plan;
}

/** 「12.8 수업」/「오늘 수업」. */
export function lectureDay(date: string, todayKey: string): string {
  if (date === todayKey) return "오늘 수업";
  const [, month, day] = date.split("-");
  return `${Number(month)}.${Number(day)} 수업`;
}

const WEEKDAYS = ["일", "월", "화", "수", "목", "금", "토"];

/** 학습일 키 「2026-12-06」 → 「12월 6일 일요일」. */
export function dayLabel(dateKey: string): string {
  const date = new Date(`${dateKey}T12:00:00`);
  return `${date.getMonth() + 1}월 ${date.getDate()}일 ${WEEKDAYS[date.getDay()]}요일`;
}
