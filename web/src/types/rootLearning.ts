import type { BankAnswer, BankQuestion, BankRating } from './bank';
export type RootPdfSlide = {sourceId:string;sourceSha256:string;sourceFilename:string;page:number;url:string;
  /** API path streaming the same frozen PDF; PDF.js cannot fetch the signed R2 URL (no CORS rule). */
  proxyPath?:string;
  /** Quiz Bank와 같은 내용 대조로 고른 핵심 지면(판의 근거 보강이 있을 때만). */
  primary?:boolean;
  /** 족보 지면의 연도·문항 번호(「2023 79번」). */
  references?:string[];
  /** 족집게형 강의에서 교수가 짚은 쪽(marked-links/1). 옛 서버는 보내지 않는다. */
  marked?:boolean};
export type RootPolicy = {id: string; day_hour: number; deadline_offset: number} & (
  {intervals: number[]} | {mode:'adaptive'; initial_days:number; success_growth:number; partial_factor:number; max_days:number; exam_fraction:number});
export type RootSummary = {total: number; learned: number; recalled: number; unseen: number; unready: number;
  importantUnseen: number; newToday: number; recallChange: number; recallLearningChange:number; recallTimeChange:number;
  /** Main-Quiz 학습률 0~100(서버 root_learning/score.py). 지도 목표가 없으면 null. */
  score?: number | null;
  /** 카드(문항) 단위 단계 수(2026-12-01-card-count-today-all). 화면은 이 값만 보인다. 옛 서버는 보내지 않는다. */
  cards?: {total:number; unseen:number; recognized:number; retrieving:number; retained:number};
  targets: {id:string; learned:boolean; recalled:boolean; important:boolean; ready:boolean; status:string}[]};
export type RootPlan = {tasks:{task_id:string; direction_id:string; question_id:string; reason:string}[];
  newGoalQuota:number; days:number|null; habitualTasks:number|null; deadline:string|null;
  preparedUnseen:number; unpreparedGoals:number; scopeNote:string};
export const ROOT_TIERS=['Essential','Core','Important','Optional'] as const;
export type RootTierName=typeof ROOT_TIERS[number];
export type RootFocus={tiers:RootTierName[]; counts:Record<RootTierName,number>;
  /** 선행 문항 포함/미포함(2026-11-18-prereq-toggle). 없으면 포함. */
  prereqs?:boolean;
  /** 미열람 먼저(2026-12-02-mix-unseen-first). 없으면 꺼짐. */
  unseenFirst?:boolean};
/** 모아풀기 시작 화면(2026-11-18-mix-options). 미열람·복습 대상·나중 — 강의 목록 칸과 같은 단위. */
export type RootMixKind='unseen'|'due'|'later';
export type RootMixOrder='ordered'|'random';
export type RootMixOptions={tiers:RootTierName[]; unseen:boolean; ignoreSchedule:boolean; order:RootMixOrder; prereqs?:boolean; unseenFirst?:boolean;
  /** 오답 풀기(2026-12-08-wrong-notes-redesign): 오답노트 문항만. 서버가 저장한 회차 조건에는 unseen·ignoreSchedule이 없다. */
  wrong?:boolean;
  /** 별표 모아풀기(2026-12-08-mq-star): 별표 문항만. wrong과 같이면 둘 다인 문항만. */
  starred?:boolean};
/** 모아풀기 회차의 묶음(2026-11-19-mix-urgency-order): 앞 due칸은 복습 대상, 다음 unseen칸은 미열람, 나머지는 복습 주기 이전.
 *  urgency는 그 나머지 칸마다 급함 값(작을수록 급함). 옛 회차는 없다. */
export type RootMixPhases={due:number; unseen:number; urgency:number[];
  /** 미열람 먼저(2026-12-02-mix-unseen-first): 칸이 미열람 → 복습 대상 순이다. */
  unseenFirst?:boolean};
export type RootMixInfo={revision:string; title:string; counts:Record<RootTierName,Record<RootMixKind,number>>;
  /** 이 강의에 저장한 오늘 학습 중요도(2026-11-27-mix-lane-focus). 시작 화면 강의별 기본값. 고른 적 없으면 null, 옛 서버는 없다. */
  focus?:RootTierName[]|null;
  /** 중요도마다 지금 오답노트에 있는 과제 수(오답 풀기 시작 화면). 옛 서버는 없다. */
  wrong?:Record<RootTierName,number>;
  /** 중요도마다 별표 붙은 과제 수(2026-12-08-mq-star). 옛 서버는 보내지 않는다. */
  starred?:Record<RootTierName,number>;
  /** 오늘 안 끝난 모아풀기 회차. 같은 조건으로 시작하면 이어 푼다. */
  open:{sessionId:string; options:RootMixOptions; left:number; phases?:RootMixPhases}[];
  /** 오늘 다 푼 모아풀기 회차. 새로고침 전에 끝낸 강의를 마침 화면에 남긴다. 옛 서버는 보내지 않는다. */
  closed?:{sessionId:string; options:RootMixOptions; count:number}[]};
/** 강의 목록 카드 열(문항 단위). Quiz Bank `CardProgress`와 같은 단계 이름. */
/** 카드(문항) 단위 단계 수. newToday: 오늘 계획의 아직 안 본 카드(2026-11-24, 옛 API는 없을 수 있다). */
export type RootQuestionProgress = {total:number; unseen:number; recognized:number; retrieving:number; retained:number; reviewDue:number; newToday?:number};
export type RootOverview = {revision:string; title:string; policyReady:boolean; message?:string;
  policy?:RootPolicy; summary:RootSummary|null; plan:RootPlan|null; sessionId:string|null; preparationProblems?:number;
  questionProgress?:RootQuestionProgress;
  /** 오늘 학습 중요도 필터(2026-11-12). plan은 tiers로 거른 결과, counts는 준비된 과제 수(거르기 전). */
  focus?:RootFocus;
  /** 오늘 학습 흐름에서 지나간 자리 수(2026-11-14 이어 풀기). sessionId가 없고 0보다 크면 오늘 목록을 다 푼 것 → 「더 풀기」. */
  todayDone?:number;
  /** 사진 반입 판(2026-11-15): 시작 화면에 「순서대로/랜덤」을 보인다. order는 진행 중 회차의 지금 순서(없으면 null). */
  orderChoice?:boolean; order?:'ordered'|'random'|null;
  scope?:{label:string; limitations:string[]; included:string[]; excluded:string[]};
  /** 개념 지도가 없는 판이면 false(2026-12-01-question-map-split). 옛 서버는 보내지 않는다(있음). */
  conceptMap?:boolean};
export type RootView = {sessionId:string; revision:string; version:number; day:string; policy:RootPolicy;
  position:number; count:number; finished:boolean; blocked:string|null; canUndo:boolean; mapSeen:boolean; summary:RootSummary;
  /** 이 판에서 내 문제를 만들 수 있다(root-generation/4, 2026-11-15). 옛 서버는 보내지 않는다. */
  mineEnabled?:boolean;
  task:{id:string; question:BankQuestion; answer:RootAnswer|null; response:string|null; attempted:boolean|null; helped:boolean;
    /** 뒤 과제의 문항 선행이라 오늘 목록에 들어왔다(2026-11-16). 옛 서버는 보내지 않는다. */
    prerequisite?:boolean;
    /** 별표(2026-12-08-mq-star). 옛 서버는 보내지 않는다(그때는 별표 단추를 그리지 않는다). */
    starred?:boolean}|null};
export type RootAnswer = BankAnswer&{reviewNotes?:{source:string;verdict:string;note:string;suggested_answer:string;
    /** 문항 검토가 정답에 남긴 지적(흠 표시 후 서비스, 2026-11-30). 접힌 기록이 아니라 「검토 의견」으로 바로 보인다. */
    opinion?:boolean}[];
  reviewIssues?:string[];sourceLinks?:{label:string;url:string}[];pdfSlides?:RootPdfSlide[];
  /** 족보(exam) 원본의 지면. 강의록 슬라이드와 따로 그린다. */
  jokboPdfSlides?:RootPdfSlide[];
  /** 판의 근거 보강이 있어 pdfSlides의 primary가 실제 판정이다. */
  slideFocusKnown?:boolean;
  /** 뒷면 「내 메모」(2026-11-15). 나만 본다. 옛 서버는 보내지 않는다(그때는 메모 칸을 그리지 않는다). */
  memo?:string};
/** Read-only look-ahead of one session position (GET …/prepare). Records nothing; display only until /events confirms. */
export type RootFrame = {position:number; taskId:string; blocked:string|null;
  task:{id:string; question:BankQuestion; answer:RootAnswer; helped:boolean; prerequisite?:boolean; starred?:boolean}|null};
export type RootAction = {kind:'reveal'|'rate'|'skip'|'exclude'|'map'|'undo'; attempted?:boolean; response?:string; helped?:boolean;stimulusHashes?:string[];
  choicesShown?:boolean;
  grade?:'missed'|'partial'|'independent';selfRating?:BankRating};
/** 문항 지도의 한 문항(2026-12-01-question-map-split). 순서는 학습 순서, 선행은 지도에 있는 문항만. */
export type RootQuestionMapRow = {questionId:string; tier:string; format:string; question:string; answer:string; figures:number;
  page:number|null; prerequisites:string[]};
export type RootMapData = {
  /** 옛 서버는 보내지 않는다: questionMap이 없으면 화면은 개념 지도만 연다. conceptMap이 false면 개념 지도가 없는 판이다. */
  questionMap?:RootQuestionMapRow[]; conceptMap?:boolean;
  concepts:{concept_id:string;label:string;parent_ids:string[]}[];
  currentConceptIds?:string[];
  readyDirectionIds?:string[];
  relations:{relation_id:string;from_id:string;to_id:string;kind:string;reason:string}[];
  targets:{target_id:string;title:string;role:string;concept_ids:string[];evidence?:{source_id:string;locator?:string;pages?:number[]}[];
    directions:{direction_id:string;cue:string;answer_scope:string;requirement:string}[];
    importance:Record<string,{status:string;reason:string}>}[];
  points?:{point_id:string;text:string;target_ids:string[];scope_status:string;reason:string}[];
  coverage?:{point_id:string;status:string;reason:string;confirmed_direction_ids:string[];missing_direction_ids:string[];unknown_direction_ids:string[];partial_direction_ids:string[]}[];
  scope:{label:string;limitations:string[]}};
/** 강의 문항 전체 보기(2026-11-23-lecture-question-list). 목록은 그림·슬라이드 없이 쪽 번호만, 상세는 풀이 화면과 같은 앞면·답면. */
export type RootListPage = {sourceId:string; page:number; exam:boolean};
export type RootListRow = {question:BankQuestion&{figures:number}; answer:BankAnswer; pages:RootListPage[]; planned:boolean};
export type RootQuestionList = {revision:string; title:string; editable:boolean;
  sources:{sourceId:string; exam:boolean; label:string}[]; questions:RootListRow[]};
export type RootQuestionDetail = {question:BankQuestion; answer:RootAnswer};
/** 오답노트 퀴즈 탭(`GET /api/root-learning/wrong-notes`, 2026-12-08-wrong-notes-redesign): 마지막 평가가 Again인 문항과 별표 문항(2026-12-08-mq-star).
 *  앞면은 그림·선지 없이 가볍다. 카드가 보이면 상세(`…/questions/{id}/detail`)가 풀이 화면과 같은 앞면·답면을 준다. */
export type RootWrongNote = {subject:string; runId:string; taskId:string; questionId:string; lastAt:string|null; wrongCount:number;
  /** 별표(2026-12-08-mq-star). 응답의 `stars`가 참일 때만 화면이 별표를 그린다. */
  starred:boolean;
  /** 거짓 = 오답이 아니라 별표로만 담겼다(X 없음, 오답 풀기에 안 들어감). 옛 서버는 보내지 않는다(그때는 모두 오답). */
  wrong?:boolean; question:BankQuestion&{figures:number}};
export type RootWrongNotes = {lectures:{subject:string; runId:string; revision:string; title:string; date:string; count:number}[];
  items:RootWrongNote[]; stars:boolean};
