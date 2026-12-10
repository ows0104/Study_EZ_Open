/**
 * 풀이 화면 단축키의 행동 표와 키 판정 (2026-12-03 사용자 「단축키를 사용자마다 바꿀 수 있게 하자」,
 * docs/changes/2026-12-03-custom-shortcuts).
 *
 *   상황(예습·복습·족보) → Phase(앞면·뒷면) → 행동(공통 / 문제유형마다) → 키 여러 개
 *
 * 규칙은 하나다: **같은 상황의 같은 Phase에서 서로 다른 행동은 같은 키를 쓰지 못한다.**
 * 문제유형은 「단축키 지정」 창이 무엇을 먼저 보일지 고르는 데만 쓴다 — 유형이 달라도 같은 Phase면 키를 나눠 쓰지 않는다
 * (힌트·사진·선지처럼 유형이 겹쳐 나오는 문항이 있어서, 유형별로 풀면 한 키가 두 행동을 부르는 문항이 생긴다).
 *
 * 이 파일은 React·API를 모른다(web/tests/shortcuts.test.cjs가 그대로 읽는다). 저장은 store.ts.
 * 화면에 행동을 더하면 여기 한 줄, 그 화면의 키 처리 한 갈래, notices/GuidePage.tsx를 같이 고친다.
 */
export type ShortcutContext = 'preview' | 'review' | 'jokbo';
export type Phase = 'front' | 'back';
export type ShortcutAction = {
  /** `<상황>.<행동>`. 서버에 저장되는 이름이라 바꾸면 그 행동을 바꿔 둔 사람의 설정이 기본값으로 돌아간다. */
  id: string;
  context: ShortcutContext;
  phases: readonly Phase[];
  /** 'common'이거나 그 상황의 문제유형(KIND_LABEL의 키). */
  kind: string;
  label: string;
  /** 기본 키. 빈 목록이면 버튼만 있는 행동이다(원하면 키를 붙인다). */
  keys: readonly string[];
};
/** 기본값에서 바꾼 행동만: {행동 ID: [키, …]}. 빈 목록은 「키 없음」. */
export type Overrides = Record<string, string[]>;
export type Bindings = Record<string, string[]>;

export const CONTEXT_LABEL: Record<ShortcutContext, string> = { preview: '예습', review: '복습', jokbo: '족보' };
export const PHASE_LABEL: Record<Phase, string> = { front: '앞면', back: '뒷면' };
/** 문제유형 이름. 적힌 순서가 창에 보이는 순서다. */
export const KIND_LABEL: Record<ShortcutContext, Record<string, string>> = {
  preview: { common: '공통' },
  review: {
    common: '공통', recall: '주관식 (선지를 펴 볼 수 있는 문항)', choices: '선지·순서가 보일 때',
    order: '순서 맞추기', clue: '힌트가 있는 문항', photos: '사진이 여러 장인 문항',
  },
  jokbo: { common: '공통', choices: '선지가 있는 문항' },
};
export const MAX_KEYS = 8;

const FRONT = ['front'] as const, BACK = ['back'] as const, BOTH = ['front', 'back'] as const;
const picks = (context: ShortcutContext): ShortcutAction[] => Array.from({ length: 9 }, (_, i) => (
  { id: `${context}.pick${i + 1}`, context, phases: FRONT, kind: 'choices', label: `${i + 1}번 고르기`, keys: [String(i + 1)] }));

export const ACTIONS: readonly ShortcutAction[] = [
  // ── 예습 (lecture/PreQuiz.tsx)
  { id: 'preview.reveal', context: 'preview', phases: FRONT, kind: 'common', label: '답과 설명 보기', keys: ['Space', 'Enter'] },
  { id: 'preview.unsure', context: 'preview', phases: BACK, kind: 'common', label: '아직 헷갈려요', keys: ['1'] },
  { id: 'preview.understood', context: 'preview', phases: BACK, kind: 'common', label: '이해했어요', keys: ['2', 'Space', 'Enter'] },
  { id: 'preview.undo', context: 'preview', phases: BOTH, kind: 'common', label: '되돌리기', keys: ['Z', 'Ctrl+Z'] },

  // ── 복습 Main-Quiz (bank/RootSolve.tsx, 사진은 bank/BankQuestion.tsx)
  // 먼저 떠올리는 객관식(선지가 가려진 문항)에서는 「답 보기」의 첫 번째가 선지를 편다.
  { id: 'review.reveal', context: 'review', phases: FRONT, kind: 'common', label: '답 보기', keys: ['Space', 'Enter'] },
  { id: 'review.revealOnly', context: 'review', phases: FRONT, kind: 'common', label: '답만 보기', keys: [] },
  { id: 'review.mode', context: 'review', phases: FRONT, kind: 'common', label: '객관식 전환', keys: [] },
  { id: 'review.choices', context: 'review', phases: FRONT, kind: 'recall', label: '선지 보기·접기', keys: ['V'] },
  ...picks('review'),
  { id: 'review.unplace', context: 'review', phases: FRONT, kind: 'order', label: '마지막 단계 빼기', keys: ['Backspace'] },
  { id: 'review.again', context: 'review', phases: BACK, kind: 'common', label: 'Again', keys: ['1'] },
  { id: 'review.hard', context: 'review', phases: BACK, kind: 'common', label: 'Hard', keys: ['2'] },
  { id: 'review.good', context: 'review', phases: BACK, kind: 'common', label: 'Good', keys: ['3'] },
  { id: 'review.easy', context: 'review', phases: BACK, kind: 'common', label: 'Easy', keys: ['4'] },
  { id: 'review.undo', context: 'review', phases: BOTH, kind: 'common', label: '되돌리기', keys: ['Z', 'Ctrl+Z', 'Meta+Z'] },
  { id: 'review.exclude', context: 'review', phases: BOTH, kind: 'common', label: '제외하기', keys: ['Delete'] },
  { id: 'review.skip', context: 'review', phases: BOTH, kind: 'common', label: '이 문제 보류', keys: [] },
  { id: 'review.pause', context: 'review', phases: BOTH, kind: 'common', label: '타이머 일시정지·재개', keys: ['Tab'] },
  { id: 'review.timer', context: 'review', phases: BOTH, kind: 'common', label: '타이머 켜기·끄기', keys: [] },
  { id: 'review.clue', context: 'review', phases: BOTH, kind: 'clue', label: '힌트 보기·접기', keys: ['H'] },
  // 별표(2026-12-08-mq-star): 족보와 같은 키. 별표 문항은 오답노트 퀴즈 탭에 보인다.
  // 별표 기본 키는 `(2026-12-08 사용자 「별표 단축키 일괄적으로 `로」 — 12-03의 Q에서 되돌림). 자판 자리라 한글 입력 중에도 같다.
  { id: 'review.star', context: 'review', phases: BOTH, kind: 'common', label: '별표', keys: ['`', 'Shift+`'] },
  // 메모(2026-12-09-quiz-memo 사용자 「단축키 m을 배정」): 답을 본 뒤 「메모 쓰기·고치기」를 연다. 쓰는 동안은 글자 M이다.
  { id: 'review.memo', context: 'review', phases: BACK, kind: 'common', label: '메모 쓰기·고치기', keys: ['M'] },
  { id: 'review.photoPrev', context: 'review', phases: BOTH, kind: 'photos', label: '이전 사진', keys: ['ArrowLeft'] },
  { id: 'review.photoNext', context: 'review', phases: BOTH, kind: 'photos', label: '다음 사진', keys: ['ArrowRight'] },

  // ── 족보 (jokbo/JokboPage.tsx의 JokboSolve — 강의 하나·모아풀기 공용)
  { id: 'jokbo.reveal', context: 'jokbo', phases: FRONT, kind: 'common', label: '답 보기·확인', keys: ['Enter', 'Space'] },
  ...picks('jokbo'),
  // 답 화면은 담기·빼기 두 단추(2026-12-03). 다음 = 기본 선택(틀리면 담기, 맞으면 빼기).
  // 담기 1 · 빼기 2(2026-12-03 사용자 「오답노트에 넣기 빼기에도 기본 단축키 1 2」). 선지 고르기 숫자는 앞면만이라 겹치지 않는다.
  { id: 'jokbo.next', context: 'jokbo', phases: BACK, kind: 'common', label: '다음(틀리면 담기·맞으면 빼기)', keys: ['Enter', 'Space'] },
  { id: 'jokbo.keep', context: 'jokbo', phases: BACK, kind: 'common', label: '오답노트에 담고 다음', keys: ['1'] },
  { id: 'jokbo.drop', context: 'jokbo', phases: BACK, kind: 'common', label: '오답노트에서 빼고 다음', keys: ['2'] },
  // Shift+`: Shift를 누른 채로도 켜고 끈다(2026-12-03 jokbo-star-q의 Shift+Q를 이음, tests/jokbo-notes).
  { id: 'jokbo.star', context: 'jokbo', phases: BOTH, kind: 'common', label: '별표', keys: ['`', 'Shift+`'] },
  { id: 'jokbo.memo', context: 'jokbo', phases: BACK, kind: 'common', label: '메모 쓰기·고치기', keys: ['M'] },
  { id: 'jokbo.undo', context: 'jokbo', phases: BOTH, kind: 'common', label: '되돌리기', keys: ['Z', 'Ctrl+Z', 'Meta+Z'] },
];
const BY_ID = new Map(ACTIONS.map(action => [action.id, action]));
export const actionOf = (id: string): ShortcutAction | undefined => BY_ID.get(id);
export const actionsOf = (context: ShortcutContext): ShortcutAction[] => ACTIONS.filter(a => a.context === context);

// ───────────────────────────────────────────────────────── 키 이름

const MOD_KEYS = new Set(['Control', 'Shift', 'Alt', 'AltGraph', 'Meta', 'OS', 'CapsLock', 'NumLock', 'ScrollLock', 'Fn', 'Hyper', 'Super']);
const PUNCT: Record<string, string> = {
  Backquote: '`', Minus: '-', Equal: '=', BracketLeft: '[', BracketRight: ']', Backslash: '\\',
  Semicolon: ';', Quote: "'", Comma: ',', Period: '.', Slash: '/',
};
/** 서버(server/app/routes/me.py `_SHORTCUT_KEY`)와 같은 모양. */
const TOKEN = /^((?:(?:Ctrl|Alt|Shift|Meta)\+){0,4})([A-Za-z][A-Za-z0-9]{1,15}|[!-~])$/;
type KeyLike = { key: string; code?: string; ctrlKey?: boolean; altKey?: boolean; shiftKey?: boolean; metaKey?: boolean };

/**
 * 눌린 키의 이름. 글자·숫자·기호는 **자판의 자리**로 읽는다 — 한글 입력 상태(ㅋ)나 Caps Lock이어도 Z는 Z다.
 * 숫자 패드의 숫자는 윗줄 숫자와 같은 키로 본다. 조합 키만 누른 것, 자리를 모르는 글자는 null.
 */
export function keyToken(event: KeyLike): string | null {
  const code = event.code ?? '', key = event.key ?? '';
  let base: string | null = null, m: RegExpExecArray | null;
  if ((m = /^Key([A-Z])$/.exec(code))) base = m[1];
  else if ((m = /^Digit([0-9])$/.exec(code))) base = m[1];
  else if ((m = /^Numpad([0-9])$/.exec(code)) && key === m[1]) base = m[1];
  else if (code === 'Space' || key === ' ' || key === 'Spacebar') base = 'Space';
  else if (PUNCT[code]) base = PUNCT[code];
  else if (!key || MOD_KEYS.has(key) || key === 'Dead' || key === 'Unidentified' || key === 'Process') base = null;
  else if (key.length === 1) base = /^[!-~]$/.test(key) ? key.toUpperCase() : null;
  else base = /^[A-Za-z][A-Za-z0-9]{1,15}$/.test(key) ? key : null;
  if (!base) return null;
  const mods = [event.ctrlKey && 'Ctrl', event.altKey && 'Alt', event.shiftKey && 'Shift', event.metaKey && 'Meta'].filter(Boolean);
  return [...mods, base].join('+');
}

function parts(token: string): { mods: string[]; base: string } | null {
  const m = TOKEN.exec(token);
  if (!m) return null;
  const mods = m[1] ? m[1].slice(0, -1).split('+') : [];
  return new Set(mods).size === mods.length ? { mods, base: m[2] } : null;
}
/** 지정할 수 있는 키인가. Esc는 창 닫기·지정 취소에 쓴다. */
export function isBindable(token: string): boolean {
  const p = parts(token);
  return !!p && p.base !== 'Escape' && p.base !== 'Esc';
}

const BASE_LABEL: Record<string, string> = {
  Delete: 'Del', ArrowLeft: '←', ArrowRight: '→', ArrowUp: '↑', ArrowDown: '↓', Escape: 'Esc', Insert: 'Ins',
  PageUp: 'PgUp', PageDown: 'PgDn',
};
/** 화면에 보이는 키 이름: `Meta+Z` → `⌘+Z`, `Delete` → `Del`. */
export function keyLabel(token: string): string {
  const p = parts(token);
  if (!p) return token;
  return [...p.mods.map(mod => (mod === 'Meta' ? '⌘' : mod)), BASE_LABEL[p.base] ?? p.base].join('+');
}
/** `aria-keyshortcuts` 값. 키가 없으면 undefined(속성을 안 단다). */
export function ariaKeys(keys: readonly string[] | undefined): string | undefined {
  const out = (keys ?? []).map(token => {
    const p = parts(token);
    return p ? [...p.mods.map(mod => (mod === 'Ctrl' ? 'Control' : mod)), p.base].join('+') : '';
  }).filter(Boolean);
  return out.length ? out.join(' ') : undefined;
}

// ───────────────────────────────────────────────────────── 판정

/**
 * 바꾼 것(overrides)과 기본값을 합친, 실제로 듣는 키. 결과에는 같은 Phase에서 겹치는 키가 없다.
 * 사용자가 바꾼 행동이 먼저 키를 갖고, 안 바꾼 행동은 기본 키 가운데 남은 것만 갖는다 —
 * 나중에 기본값이 늘어 사용자가 쓰던 키와 부딪쳐도 사용자의 지정이 이긴다.
 */
export function resolveBindings(overrides: Overrides): Bindings {
  const out: Bindings = {};
  const taken = new Map<string, Set<string>>();
  const slot = (action: ShortcutAction, phase: Phase) => {
    const name = `${action.context}:${phase}`;
    let set = taken.get(name);
    if (!set) taken.set(name, set = new Set());
    return set;
  };
  const claim = (action: ShortcutAction, wanted: readonly string[]) => {
    const keys: string[] = [];
    for (const key of wanted) {
      if (keys.length >= MAX_KEYS || typeof key !== 'string' || !isBindable(key) || keys.includes(key)) continue;
      if (action.phases.some(phase => slot(action, phase).has(key))) continue;
      keys.push(key);
      for (const phase of action.phases) slot(action, phase).add(key);
    }
    return keys;
  };
  for (const action of ACTIONS) if (Array.isArray(overrides[action.id])) out[action.id] = claim(action, overrides[action.id]);
  for (const action of ACTIONS) if (!(action.id in out)) out[action.id] = claim(action, action.keys);
  return out;
}

/** 이 상황·Phase에서 이 키가 부르는 행동 ID. 없으면 null. */
export function matchAction(bindings: Bindings, context: ShortcutContext, phase: Phase, token: string | null): string | null {
  if (!token) return null;
  for (const action of ACTIONS) {
    if (action.context === context && action.phases.includes(phase) && bindings[action.id]?.includes(token)) return action.id;
  }
  return null;
}

/** 이 행동과 같은 Phase에서 이미 이 키를 쓰는 다른 행동. */
export function conflictOf(bindings: Bindings, id: string, token: string): { action: ShortcutAction; phase: Phase } | null {
  const mine = actionOf(id);
  if (!mine) return null;
  for (const other of ACTIONS) {
    if (other.id === id || other.context !== mine.context || !bindings[other.id]?.includes(token)) continue;
    const phase = mine.phases.find(p => other.phases.includes(p));
    if (phase) return { action: other, phase };
  }
  return null;
}

const same = (a: readonly string[], b: readonly string[]) => a.length === b.length && a.every((key, i) => key === b[i]);
/** 기본값과 같아진 행동은 「안 바꿈」으로 돌린다 — 기본값을 설정에 복사해 두지 않는다. */
function tidy(overrides: Overrides): Overrides {
  const out: Overrides = {};
  for (const [id, keys] of Object.entries(overrides)) {
    const action = actionOf(id);
    if (!action || !Array.isArray(keys) || same(keys, action.keys)) continue;
    out[id] = [...keys];
  }
  return out;
}

export type Change =
  | { ok: true; overrides: Overrides }
  | { ok: false; reason: string; conflict?: { action: ShortcutAction; phase: Phase } };

/** 행동에 키 하나를 더한다. 같은 Phase의 다른 행동이 쓰는 키는 받지 않는다. */
export function addKey(overrides: Overrides, id: string, token: string): Change {
  const action = actionOf(id);
  if (!action) return { ok: false, reason: '알 수 없는 행동입니다.' };
  if (!isBindable(token)) return { ok: false, reason: 'Esc는 창 닫기에 써서 지정할 수 없습니다.' };
  const bindings = resolveBindings(overrides);
  const now = bindings[id] ?? [];
  if (now.includes(token)) return { ok: false, reason: `「${keyLabel(token)}」는 이미 이 행동의 키입니다.` };
  if (now.length >= MAX_KEYS) return { ok: false, reason: `행동 하나에 키는 ${MAX_KEYS}개까지 지정할 수 있습니다.` };
  const hit = conflictOf(bindings, id, token);
  if (hit) {
    return { ok: false, reason: `「${keyLabel(token)}」는 ${PHASE_LABEL[hit.phase]}의 「${hit.action.label}」에 쓰고 있습니다. 그 행동에서 먼저 빼 주세요.` };
  }
  return { ok: true, overrides: tidy({ ...overrides, [id]: [...now, token] }) };
}

/**
 * 행동의 키 하나를 바꾼다(old) 또는 키가 없는 행동에 처음 준다(old = null). 더하지 않고 바꾼다 —
 * 설정에서 키를 누르면 그 자리의 키가 새 키로 바뀐다(2026-12-08-settings-hub, 사용자 「삭제하지 않은 채로 다른 단축키를 추가… 안되지」).
 * 같은 Phase의 다른 행동이 쓰는 키면 conflict를 돌려준다. take = true면 그 행동(들)에서 키를 빼고 이 행동에 준다(바꾸기 확인 뒤).
 */
export function setKey(overrides: Overrides, id: string, old: string | null, token: string, take = false): Change {
  const action = actionOf(id);
  if (!action) return { ok: false, reason: '알 수 없는 행동입니다.' };
  if (!isBindable(token)) return { ok: false, reason: 'Esc는 창 닫기에 써서 지정할 수 없습니다.' };
  let next = { ...overrides };
  let bindings = resolveBindings(next);
  const now = bindings[id] ?? [];
  if (old !== null && !now.includes(old)) return { ok: false, reason: '바꿀 키가 이미 없습니다.' };
  if (token === old) return { ok: true, overrides: tidy(next) };
  if (now.includes(token)) return { ok: false, reason: `「${keyLabel(token)}」는 이미 이 행동의 키입니다.` };
  for (let hit = conflictOf(bindings, id, token); hit; hit = conflictOf(bindings, id, token)) {
    if (!take) {
      return { ok: false, conflict: hit,
        reason: `「${keyLabel(token)}」는 ${PHASE_LABEL[hit.phase]}의 「${hit.action.label}」에 쓰고 있습니다.` };
    }
    next = { ...next, [hit.action.id]: (bindings[hit.action.id] ?? []).filter(key => key !== token) };
    bindings = resolveBindings(next);
  }
  const mine = bindings[id] ?? [];
  return { ok: true, overrides: tidy({ ...next, [id]: old === null ? [...mine, token] : mine.map(key => (key === old ? token : key)) }) };
}

/** 행동에서 키 하나를 뺀다. 다 빼면 그 행동은 「키 없음」이다. */
export function removeKey(overrides: Overrides, id: string, token: string): Overrides {
  const now = resolveBindings(overrides)[id] ?? [];
  return tidy({ ...overrides, [id]: now.filter(key => key !== token) });
}

/** 행동 하나(또는 한 상황 전체)를 기본값으로. */
export function resetKeys(overrides: Overrides, target: { id: string } | { context: ShortcutContext }): Overrides {
  const out: Overrides = {};
  for (const [id, keys] of Object.entries(overrides)) {
    const gone = 'id' in target ? id === target.id : actionOf(id)?.context === target.context;
    if (!gone) out[id] = keys;
  }
  return tidy(out);
}

/** 지금 화면에서 쓸 수 있는 행동인가: 이 Phase이고, 공통이거나 지금 문항의 유형에 든다. */
export function isCurrent(action: ShortcutAction, phase: Phase, kinds: readonly string[]): boolean {
  return action.phases.includes(phase) && (action.kind === 'common' || kinds.includes(action.kind));
}
