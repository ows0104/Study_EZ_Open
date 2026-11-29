export type ExamPlan = {
  examId: string;
  title: string;
  examDate: string;
  examTime: string;
  lectureCount: number;
  newToday: number;
  upcomingLectures: number;
  unassessedLectures: number;
  daysLeft: number;
  studyDeadline: number;
  learningDaysLeft: number;
  bufferDays: number;
  bufferPhase: boolean;
  assumedDailyRetention: number;
  lateLectures: number;
  dayStart: number;
  horizon: number;
  target: number;
  morningScore: number;
  currentScore: number;
  projectedScore: number;
  endTarget: number;
  netGain: number;
  forgettingLoss: number;
  requiredGain: number;
  earnedGain: number;
  remainingGain: number;
  met: boolean;
  progressPercent: number;
  reviewedToday: number;
  availableCeiling: number;
  limitedByMaterials: boolean;
};

export type LectureGoal = {
  title: string;
  dayStart: number;
  scope: "core" | "all";
  total: number;
  completed: number;
  remaining: number;
  newRemaining: number;
  reviewRemaining: number;
  unlearnedRemaining?: number;
  relearningRemaining: number;
  waiting: number;
  retryAt: number | null;
  met: boolean;
  progressPercent: number;
  reviewedToday: number;
  firstPassSeen: number;
  firstPassTotal: number;
};

export type StudyPlan = { asOf: number; plans: ExamPlan[]; lectureGoal?: LectureGoal | null; unmatchedExams: string[]; unassignedLectures: number };

/** 시험 범위에 Main-Quiz가 열린 강의가 하나도 없다 — 오늘 풀 문제가 없다(2026-11-29 사용자 「문제 없으면 숨기기」).
 *  블럭 첫날처럼 아직 공개된 문제가 없을 때 계획은 미준비 강의를 0%로 두고 하루 목표(%p)를 내지만,
 *  풀 수 없는 목표라 화면은 숫자 대신 「아직 풀 문제 없음」을 보인다. 계획 계산은 그대로다. */
export function hasNoQuestions(plan: Pick<ExamPlan, "lectureCount" | "unassessedLectures">): boolean {
  return plan.lectureCount > 0 && plan.unassessedLectures >= plan.lectureCount;
}
