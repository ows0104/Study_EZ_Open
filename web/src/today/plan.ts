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

/* ───────── 플래너형 「오늘」(2026-12-08-today-planner) ───────── */

export type PlanGroupId = "pre" | "review" | "jokbo" | "need";
/** 묶음 순서와 이름. 날짜 말(내일·오늘)은 붙이지 않는다(사용자 2026-12-08). */
export const PLAN_GROUPS: { id: PlanGroupId; title: string }[] = [
  { id: "pre", title: "예습" }, { id: "review", title: "복습퀴즈" }, { id: "jokbo", title: "미열람 족보" }, { id: "need", title: "복습 필요" },
];

/** 강의 한 줄. `count`·`unit`은 오른쪽 숫자 배지와 단위, `to`는 줄을 누르면 가는 곳(풀던 자리에서 이어진다). */
export type PlanItem = { id: string; group: PlanGroupId; title: string; professor: string; count: string; unit: string; to: string; done: boolean
  /** 밀린 일(2026-12-09): 오른쪽 「밀린 할 일」 단에 선다. 복습퀴즈는 지난 수업인데 새 카드가 남은 강의, 미열람 족보·복습 필요는 전부. */
  late?: boolean };

/** 지난 수업인데 아직 안 본 새 카드가 남았으면 밀린 복습이다. 오늘 수업의 새 카드와 복습 날짜가 된 카드만 남은 강의는 오늘 일이다. */
export const isLateReview = (row: { date: string; fresh: number }, todayKey: string) => row.fresh > 0 && row.date < todayKey;

/** 학습률이 이 값보다 낮으면 빨강(강의 목록 `rateBand`의 첫 구간)이고 「복습 필요」에 뜬다. */
export const NEED_RATE = 25;

export type JokboCount = { sameItems: number; sameSeen?: number };
export type JokboLecture = { key: string; eventKey?: string; title: string; date: string; professor?: string };

/**
 * 「미열람 족보」 줄. 오늘 전에 수업한 강의 중 **올해 같은 교수가 낸 문제**에 안 본 것이 남은 강의만 뜬다.
 * 다른 교수 족보는 안 풀어도 뜨지 않는다(사용자 2026-12-08). 숫자는 같은 교수 문제 중 안 본 수.
 */
export function jokboRows(lectures: JokboLecture[], summaries: Map<string, JokboCount>, todayKey: string, href: (eventId: string) => string): PlanItem[] {
  const rows: PlanItem[] = [];
  const seen = new Set<string>();
  for (const lecture of lectures) {
    if (!lecture.eventKey || lecture.date >= todayKey) continue;
    const eventId = lecture.eventKey.slice("event:".length);
    const summary = summaries.get(eventId);
    if (!summary || seen.has(eventId)) continue;
    seen.add(eventId);
    const left = summary.sameItems - Math.min(summary.sameItems, summary.sameSeen ?? 0);
    if (left <= 0) continue;
    rows.push({ id: `jokbo:${eventId}`, group: "jokbo", title: lecture.title, professor: lecture.professor ?? "",
      count: String(left), unit: "문제", to: href(eventId), done: false });
  }
  return rows;
}

export type NeedLecture = ReviewLecture & { professor?: string };

/** 「복습 필요」 줄. 학습률이 빨강인 열린 강의. 오늘 복습퀴즈에 이미 있는 강의(`skip`)는 같은 일을 두 번 적지 않는다. */
export function needRows(lectures: NeedLecture[], rates: Map<string, number | null>, skip: Set<string>, href: (lecture: NeedLecture) => string): PlanItem[] {
  const rows: PlanItem[] = [];
  for (const lecture of lectures) {
    if (!lecture.mainQuiz || skip.has(lecture.key)) continue;
    const rate = rates.get(lecture.key);
    if (rate === null || rate === undefined || rate >= NEED_RATE) continue;
    rows.push({ id: `need:${lecture.key}`, group: "need", title: lecture.title, professor: lecture.professor ?? "",
      count: `${Math.round(rate)}%`, unit: "학습률", to: href(lecture), done: false });
  }
  return rows;
}

/**
 * 오늘 한 번이라도 떴던 줄을 기억해 끝난 줄을 취소선으로 남긴다. 서버는 「남은 일」만 알려 주고 끝낸 일은 목록에서 사라지기 때문이다.
 * `saved`는 오늘 지금까지 뜬 줄(처음 본 모습), `pending`은 지금 남은 줄, `ready`는 값을 다 받은 묶음.
 * 값을 못 받은 묶음은 그리지 않는다 — 불러오는 동안 남은 줄이 끝난 것처럼 보이면 안 된다.
 */
export function mergeDay(saved: PlanItem[], pending: PlanItem[], ready: Set<PlanGroupId>): { items: PlanItem[]; save: PlanItem[] } {
  const now = new Map(pending.map(item => [item.id, item]));
  const known = new Set(saved.map(item => item.id));
  const save = [...saved, ...pending.filter(item => !known.has(item.id))];
  const items = save.filter(item => ready.has(item.group)).map(item => now.get(item.id) ?? { ...item, done: true });
  return { items, save };
}

/** 계정 설정 키에 쓸 짧은 이름. 강의 키에는 한글·빗금이 있어 그대로는 키가 못 된다. */
export function planHash(id: string): string {
  let h = 0x811c9dc5;
  for (let i = 0; i < id.length; i += 1) { h ^= id.charCodeAt(i); h = Math.imul(h, 0x01000193) >>> 0; }
  return h.toString(36);
}
