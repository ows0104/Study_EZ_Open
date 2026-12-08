// 좌측 메뉴·강의 패널의 순서와 고정(web/src/settings/orderPrefs.ts, shell/menuPrefs.ts, calendar/panelOrder.ts,
// 2026-12-08-settings-hub).  node --test web/tests/settings-menu.test.cjs
const { test, beforeEach } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const ts = require('typescript');

const store = new Map();
const globals = {
  localStorage: {
    getItem: key => store.get(key) ?? null,
    setItem: (key, value) => { store.set(key, String(value)); },
    removeItem: key => { store.delete(key); },
  },
  window: { dispatchEvent() {}, addEventListener() {}, removeEventListener() {} },
  Event: class {},
  setTimeout: () => 0,
};
const loaded = new Map();
function load(file) {
  if (loaded.has(file)) return loaded.get(file);
  const js = ts.transpileModule(fs.readFileSync(file, 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  }).outputText;
  const exports = {};
  loaded.set(file, exports);
  const require = name => {
    if (name === 'react') return { useSyncExternalStore: () => null, useState: () => [], useCallback: f => f };
    if (name === './api') return { api: () => new Promise(() => {}), ApiError: class extends Error {} };
    if (name === './supabase') return { auth: null };
    return load(path.join(path.dirname(file), `${name}.ts`));
  };
  vm.runInContext(js, vm.createContext({ exports, require, ...globals }));
  return exports;
}
const plain = (x) => JSON.parse(JSON.stringify(x));
const m = load(path.join(__dirname, '../src/shell/menuPrefs.ts'));
const panel = load(path.join(__dirname, '../src/calendar/panelOrder.ts'));
beforeEach(() => store.clear());

test('메뉴: 저장값이 없으면 기본 순서·모두 고정', () => {
  const prefs = m.readMenuPrefs();
  assert.deepEqual(plain(m.orderedGroup(prefs, 'study')), ['today', 'calendar', 'study', 'wrong-notes', 'notes']);
  assert.deepEqual(plain(m.orderedGroup(prefs, 'community')), ['notices']);
  assert.ok(Object.values(prefs.pinned).every(Boolean));
});

test('메뉴: 묶음 안 순서를 저장하면 다른 묶음 자리는 그대로', () => {
  m.saveGroupOrder(m.readMenuPrefs(), 'study', ['wrong-notes', 'today', 'calendar', 'study', 'notes']);
  const prefs = m.readMenuPrefs();
  assert.deepEqual(plain(m.orderedGroup(prefs, 'study')), ['wrong-notes', 'today', 'calendar', 'study', 'notes']);
  assert.deepEqual(plain(m.orderedGroup(prefs, 'community')), ['notices']);
  // 짧은 글자 값만 저장한다(계정 저장 형식과 같음).
  for (const [key, value] of [...store].filter(([key]) => key.startsWith('studyez-menu'))) {
    assert.match(key, /^[A-Za-z][A-Za-z0-9:._-]{0,63}$/);
    assert.match(value, /^[A-Za-z0-9:._-]{1,64}$/);
  }
});

test('메뉴: 고정 풀기·다시 고정·초기화', () => {
  m.pinMenu('notes', false);
  assert.equal(m.readMenuPrefs().pinned.notes, false);
  m.pinMenu('notes', true);
  assert.equal(m.readMenuPrefs().pinned.notes, true);
  m.pinMenu('today', false);
  m.saveGroupOrder(m.readMenuPrefs(), 'study', ['notes', 'today', 'calendar', 'study', 'wrong-notes']);
  m.resetMenuPrefs();
  const prefs = m.readMenuPrefs();
  assert.deepEqual(plain(m.orderedGroup(prefs, 'study')), ['today', 'calendar', 'study', 'wrong-notes', 'notes']);
  assert.equal(prefs.pinned.today, true);
});

test('메뉴: 망가진 저장값은 기본 자리', () => {
  store.set('studyez-menu-rank-today', 'x');
  store.set('studyez-menu-pin-notes', 'maybe');
  const prefs = m.readMenuPrefs();
  assert.deepEqual(plain(m.orderedGroup(prefs, 'study')), ['today', 'calendar', 'study', 'wrong-notes', 'notes']);
  assert.equal(prefs.pinned.notes, true);
});

test('강의 패널: 기본은 예습·족보·복습·학습률·강의 정보가 본문, 나머지는 더 보기', () => {
  const layout = panel.panelLayout(panel.readPanelPrefs());
  assert.deepEqual(plain(layout.body), [
    { top: 'pre', leaves: ['talk', 'prequiz'] },
    { top: 'jokbo', leaves: ['jokbo'] },
    { top: 'post', leaves: ['review', 'reviewTalk'] },
    { top: 'stats', leaves: ['stats'] },
    { top: 'info', leaves: ['info'] },
  ]);
  assert.deepEqual(plain(layout.more.map(run => run.top)), ['reads', 'memo', 'cards', 'feedback']);
});

test('강의 패널: 묶음째 옮기고, 묶음 안에서만 칸을 바꾼다', () => {
  panel.savePanelTop(['jokbo', 'post', 'pre', 'stats', 'reads', 'memo', 'cards', 'info', 'feedback']);
  panel.savePanelChildren('pre', ['prequiz', 'talk']);
  const layout = panel.panelLayout(panel.readPanelPrefs());
  assert.deepEqual(plain(layout.body), [
    { top: 'jokbo', leaves: ['jokbo'] },
    { top: 'post', leaves: ['review', 'reviewTalk'] },
    { top: 'pre', leaves: ['prequiz', 'talk'] },
    { top: 'stats', leaves: ['stats'] },
    { top: 'info', leaves: ['info'] },
  ]);
});

test('강의 패널: 고정을 풀면 더 보기로, 묶음을 풀면 묶음 칸 모두 더 보기로', () => {
  panel.pinPanelChild('post', 'reviewTalk', false);
  panel.pinPanelTop('pre', false);
  panel.pinPanelTop('memo', true);
  const layout = panel.panelLayout(panel.readPanelPrefs());
  assert.deepEqual(plain(layout.body.map(run => run.leaves)), [['jokbo'], ['review'], ['stats'], ['memo'], ['info']]);
  assert.deepEqual(plain(layout.more.slice(0, 2)), [
    { top: 'pre', leaves: ['talk', 'prequiz'] },
    { top: 'post', leaves: ['reviewTalk'] },
  ]);
  panel.resetPanelPrefs();
  assert.equal(panel.panelLayout(panel.readPanelPrefs()).body.length, 5);
});
