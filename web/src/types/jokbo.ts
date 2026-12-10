/** 강의별 족보 풀이(jokbo-solve/1). 서버 `routes/jokbo.py`, 계약 `studyez_contracts/jokbo/solve.py`. */

export type JokboSectionKind = "same" | "other" | "unknown";
export type JokboAnswerStatus = "key" | "key-multiple" | "all-correct" | "missing";

export type JokboFigure = { file: string; w?: number; h?: number; url?: string };

export type JokboExplanation = {
  text: string;
  choiceNotes?: string[];
  caution?: string | null;
  basis: { kind: "notes" | "knowledge"; pages?: number[] };
  answerCheck: "agree" | "doubt" | "no-key";
  proposedAnswers?: number[];
};

export type JokboItem = {
  id: string;
  setId: string;
  year: number;
  yearLabel: string;
  number: number;
  sharedPrompt?: string;
  stem: string;
  choices: string[];
  answers: number[];
  answerMode: "one_of" | "all_of";
  selectCount: number;
  answerStatus: JokboAnswerStatus;
  allCorrect: boolean;
  answerNote?: string;
  /** 주관식(선지 없음)의 답안지 답 글. 채점하지 않는다(answerStatus missing). */
  answerText?: string;
  verification: "verified" | "corrected" | "unverifiable" | "pending";
  correctionNote?: string;
  originalAnswers?: number[];
  /** 관리자가 사이트에서 고친 문항(2026-12-10-jokbo-site-fix). 사유는 correctionNote. */
  siteFixed?: boolean;
  repeatYears?: string[];
  figures?: JokboFigure[];
  explanation: JokboExplanation | null;
  /** 같은 문제가 나온 해 전부(합친 문제만). 대표 연도가 맨 앞. */
  years?: string[];
  /** 합친 다른 해 사본. answers는 이 문항의 선지 번호로 옮긴 것. */
  mergedFrom?: { id: string; yearLabel: string; number: number; answers: number[]; professors?: string[] }[];
  /** 해마다 답안지 답이 달랐다. */
  keyConflict?: boolean;
  /** 선지 한두 개만 다른 변형 묶음. 이어서 낸다. */
  variantGroup?: string;
};

export type JokboSection = {
  kind: JokboSectionKind;
  professors: string[];
  years: string[];
  itemIds: string[];
};

export type JokboDoc = {
  schema: "jokbo-solve/1";
  lecture: {
    eventId: string;
    runId: string | null;
    number: string;
    title: string;
    date: string;
    currentProfessors: string[];
    professorSource: "notes" | "timetable" | "none";
  };
  sections: JokboSection[];
  items: JokboItem[];
};

export type JokboSummary = {
  eventId: string;
  audience: "admin" | "all";
  items: number;
  sameItems: number;
  otherItems: number;
  unknownItems: number;
  /** 같은 교수 문제 중 내가 한 번이라도 푼 수. 여러 칸 요약(`/jokbo/summaries`)에만 온다(2026-12-08-today-planner). */
  sameSeen?: number;
};

export type JokboResponse = JokboSummary & { uploadedAt?: string; doc: JokboDoc };

/** 오답노트 표시(2026-11-14). 화면: high 모르겠음 · mid 주의 · null 괜찮음. low(예전 하 헷갈림)는 주의로 보인다(`jokbo/marks.tsx`). */
export type JokboBand = "high" | "mid" | "low";

export type JokboResult = "correct" | "wrong" | "ungraded";

export type JokboMark = {
  itemId: string;
  eventId: string;
  band: JokboBand | null;
  wrongCount: number;
  rightCount: number;
  lastResult: JokboResult | null;
  answeredAt: string | null;
  markedAt: string | null;
};

/** 답을 기록하기 직전 값. 족보 풀이 Z로 그 답을 취소할 때 그대로 돌려보낸다(2026-11-24). */
export type JokboMarkBefore = Pick<JokboMark, "band" | "markedAt" | "lastResult" | "answeredAt">;

/** `POST …/answer` 응답. */
export type JokboAnswerMark = JokboMark & { before: JokboMarkBefore };

/** 문항의 「내 메모」·별표 한 줄(`GET /api/jokbo/notes`, 2026-12-03-jokbo-memo-star). */
export type JokboItemNote = { itemId: string; eventId: string; memo: string; starred: boolean };

/** 오답노트 한 줄(`GET /api/jokbo/wrong-notes`). 화면이 강의별로 묶는다. */
export type JokboNoteEntry = {
  mark: JokboMark;
  memo: string;
  starred: boolean;
  lecture: { eventId: string; number: string; title: string; date: string };
  kind: JokboSectionKind;
  professors: string[];
  item: JokboItem;
};

export type JokboNotes = { items: JokboNoteEntry[]; missing: number };
