/** 로그인 직후 무엇을 그릴지 정하는 값. 승인 게이트를 지나지 않는 응답이다. */
export type Me = {
  id: string;
  email: string;
  /** 본인이 적은 이름. 빈 문자열이면 아직 안 적었다. 운영자만 보는 값이다(2026-12-17-signup-name). */
  name: string;
  /**
   * **플랫폼 관리자인가.** 학번을 가로지르는 일(학번 등록·러너 토큰·운영자 지정·전체 공지·기본 프롬프트·피드백함)을 한다.
   * Spotter도 `/api/me`의 이 값을 읽으므로 뜻을 넓히지 않는다.
   */
  isAdmin: boolean;
  /**
   * **내 학번을 관리할 수 있는가.** 플랫폼 관리자와 그 학번의 운영자가 참이다.
   * 화면의 「관리」와 강의 옆 관리 도구는 전부 이것을 본다.
   */
  canManage: boolean;
  isApproved: boolean;
  /** 내 학번. 아직 안 골랐으면 null이고 그때는 어느 학번의 강의도 안 보인다. */
  cohort: Cohort | null;
  /** 학번이 둘 이상인가. 하나뿐이면 학번 고르기·학번 이름·학번 관리를 그리지 않는다. */
  multiCohort: boolean;
};

/** 학번(cohort). 시간표·강의·자료·공지·관리 화면이 학번마다 따로다. */
export type Cohort = { id: string; label: string };

/** 관리 화면의 학번 한 줄. 플랫폼 관리자는 전부, 운영자는 자기 학번만 받는다. */
export type AdminCohort = Cohort & {
  mine: boolean;
  people: number;
  operators: string[];
  autoMainQuiz: boolean;
  /** environment = 첫 학번(서버 환경 변수의 토큰), issued = 발급됨, none = 아직 없음. */
  runnerToken: "environment" | "issued" | "none";
  runnerSeenAt: string | null;
};

export type AppUser = {
  id: string;
  email: string;
  /** 본인이 적은 이름. 안 적은 사람은 빈 문자열이다. */
  name: string;
  /** 플랫폼 관리자. */
  isAdmin: boolean;
  /** 이 학번의 운영자. */
  isOperator: boolean;
  /** 학번을 아직 안 고른 사람은 null. 승인하면 승인한 사람의 학번으로 들어온다. */
  cohort: string | null;
  isApproved: boolean;
  createdAt: string | null;
};

/**
 * 사람 하나의 이용현황. **서버가 세는 것은 웹에서 한 것과 받아 간 것뿐이다.**
 *
 * apkg로 나간 풀이는 안키가 들고 서버에 안 남는다. 그래서 이 수들을 더해
 * "얼마나 공부했나"로 그리면 안 된다 — 사연은 `server/app/routes/usage.py` 머리에 있다.
 *
 * **`cards`·`decks`·`opens`는 고른 기간 안의 값이다.** `lastAt`만 기간을 안 탄다.
 */
export type UsageRow = {
  activities: Record<string, UsageActivityMetric>;
  previewCreates: number;
  id: string;
  email: string;
  isAdmin: boolean;
  /** Study_EZ에 들어갈 수 있는가. **0이 「안 썼다」인지 「못 썼다」인지를 가른다.** */
  hasAccess: boolean;
  joinedAt: string | null;
  /** 마지막으로 무엇이든 한 때. `null`이면 한 번도 안 열었다. **기간을 안 탄다.** */
  lastAt: string | null;
  /** 이 기간에 웹에서 푼 카드 수. 한 줄이 한 장이라 같은 카드를 여러 번 봐도 한 장이다. */
  cards: number;
  quizzes: { pre: number; main: number; bank: number };
  /** 현재 남아 있는 개인 예습의 최종 저장이 선택 기간에 속하는 강의 수. */
  previewSaves: number;
  /** 목적별 최종 요청이 선택 기간에 속하는 고유 강의 수. */
  fileRequests: Record<FileRequestPurpose, number>;
  /** 호환용 파일 요청 강의 수. 자동 첨부와 과거 목적 미상을 포함한다. 다운로드 수로 표시하지 않는다. */
  decks: number;
  /**
   * 이 기간에 예습 링크를 연 편 수. `share`가 기본 링크, `mine`이 개인 대화다.
   *
   * **우리 화면에서 누른 것만 든다** — 링크를 복사해 받은 사람이 연 것은 그 주소가
   * 서버를 안 지나므로 안 들어온다.
   */
  opens: { share: number; mine: number };
  /** 저장해 둔 개인 예습 대화 수. 기간을 안 탄다 — 펴서 보는 자리에 쓴다. */
  previews: number;
  /** 예습 프롬프트를 고쳐 썼는가. 비어 있으면 화면의 기본 문구를 쓴다. */
  prompt: { custom: boolean; chars: number };
};

/** 무엇을 잰 기간인가. `to`가 `null`이면 지금까지다. */
export type UsageWindow = {
  key: string;
  /** 「이번 블럭 · 미생물학」처럼 **무엇인지**를 적어서 온다. */
  label: string;
  from: string | null;
  to: string | null;
};

export type UsageBoard = UsageActivityCatalog & {
  now: string;
  /**
   * **고른 것이 아니라 실제로 잰 기간이다.** 블럭이 아직 없으면 서버가 최근 7일로
   * 내려앉히고 그 사실이 여기 온다.
   */
  window: UsageWindow;
  /** 고를 수 있는 기간들. 순서가 화면의 버튼 순서다. */
  windows: { key: string; label: string }[];
  /**
   * 예습 링크 열기가 **언제부터 남았는가**. 표가 선 날이다.
   *
   * 이 값이 있어야 화면이 0을 「안 했다」와 「기록이 없다」로 가를 수 있다.
   */
  opensSince: string | null;
  users: UsageRow[];
};

/** 한 사람이 강의 하나에서 한 것. `title`이 비면 지워진 편이다. */
export type UsageLecture = {
  activities: Record<string, UsageActivityMetric>;
  previewCreates: { count: number; lastAt: string | null };
  subject: string;
  runId: string;
  title: string;
  date: string | null;
  /** `selfCorrect`는 **본인이 맞다고 찍은 것**이다. 서버 판정이 아니다. */
  pre: { cards: number; selfCorrect: number; grades: number };
  main: { cards: number; selfCorrect: number; grades: number };
  bank?: { cards: number; selfCorrect: number; grades: number };
  grabs: string[];
  fileRequests: UsageFileRequest[];
  /** 이 편의 개인 대화를 저장해 뒀는가. */
  preview: boolean;
  previewSavedAt: string | null;
  quizLastAt: { pre: string | null; main: string | null; bank: string | null };
  /** 이 편의 예습 링크를 우리 화면에서 누른 **횟수**. 요약과 달리 편이 아니다. */
  opens: { share: number; mine: number };
  opensAt: { share: string | null; mine: string | null };
  lastAt: string | null;
};

export type FileRequestPurpose = "download" | "view" | "preview_attach" | "review_attach" | "quiz_attach" | "unknown";

export type UsageFileRequest = {
  kind: string;
  purpose: FileRequestPurpose;
  count: number;
  firstAt: string;
  lastAt: string;
};

export type UsageDetail = UsageActivityCatalog & {
  /** `previewPrompt`는 고쳐 쓴 사람만 값이 있다. 빈 문자열이 곧 「기본 문구」다. */
  user: { id: string; email: string; previewPrompt: string };
  now: string;
  lectures: UsageLecture[];
};

/** 한 사람의 시간순 행동. 30분 넘게 조용하면 묶음이 갈리고, 묶음 안은 강의·행동마다 한 줄이다. */
export type UsageTimeline = {
  user: { id: string; email: string };
  now: string;
  window: { key: string; label: string; from: string | null; to: string | null };
  gapMinutes: number;
  sessions: { from: string; to: string; items: {
    subject: string; runId: string; title: string; action: string; count: number;
    /** 자료 요청이면 받은 자료 갈래(notes_prev …). */
    notes: string[];
  }[] }[];
};

/** Server-owned catalog: new registered actions render without a second UI list. */
export type UsageActivityMetric = { count: number; lastAt: string | null; grades?: number };
export type UsageActivityDefinition = { key: string; label: string; group: string; summaryUnit: string; detailUnit: string; filePurpose: string | null };
export type UsageActivityCatalog = { activityCatalog: UsageActivityDefinition[]; activityGroups: {key: string; label: string}[] };
