// 좌측 메뉴 고정·순서(web/src/shell/menuPrefs.ts, 2026-12-08-settings-hub).  node --test web/tests/settings-menu.test.cjs
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const ts = require('typescript');

function load(file, globals = {}) {
  const js = ts.transpileModule(fs.readFileSync(file, 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  }).outputText;
  const context = vm.createContext({ exports: {}, require: () => ({ useSyncExternalStore: () => null }), ...globals });
  vm.runInContext(js, context);
  return context.exports;
}
const plain = (x) => JSON.parse(JSON.stringify(x));
const store = new Map();
const m = load(path.join(__dirname, '../src/shell/menuPrefs.ts'), {
  localStorage: { getItem: key => store.get(key) ?? null, setItem: (key, value) => { store.set(key, value); } },
  window: { dispatchEvent() {}, addEventListener() {}, removeEventListener() {} },
  Event: class {},
});
const empty = { order: [], hidden: [] };

test('저장값이 없으면 기본 순서', () => {
  assert.deepEqual(plain(m.orderedGroup(empty, 'study')), ['today', 'calendar', 'study', 'wrong-notes', 'notes']);
  assert.deepEqual(plain(m.orderedGroup(empty, 'community')), ['notices']);
});

test('묶음 안에서만 옮기고, 다른 묶음 순서는 그대로', () => {
  const moved = m.moveMenu(empty, 'study', 'wrong-notes', 0);
  assert.deepEqual(plain(m.orderedGroup(moved, 'study')), ['wrong-notes', 'today', 'calendar', 'study', 'notes']);
  assert.deepEqual(plain(m.orderedGroup(moved, 'community')), ['notices']);
  const last = m.moveMenu(moved, 'study', 'wrong-notes', 99);
  assert.deepEqual(plain(m.orderedGroup(last, 'study')), ['today', 'calendar', 'study', 'notes', 'wrong-notes']);
});

test('저장값에 없는 새 메뉴는 기본 순서에서 바로 앞 메뉴 뒤에 끼운다', () => {
  const prefs = { order: ['calendar', 'today', 'notes'], hidden: [] };
  assert.deepEqual(plain(m.orderedGroup(prefs, 'study')), ['calendar', 'study', 'wrong-notes', 'today', 'notes']);
});

test('고정 해제·다시 고정', () => {
  const off = m.pinMenu(empty, 'notes', false);
  assert.deepEqual(plain(off.hidden), ['notes']);
  assert.deepEqual(plain(m.pinMenu(off, 'notes', true).hidden), []);
});

test('저장·읽기: 모르는 이름과 겹친 이름은 버린다', () => {
  store.set('studyez-sidebar-menu', JSON.stringify({ order: ['notes', 'nope', 'notes', 'today'], hidden: ['x', 'notices'] }));
  m.saveMenuPrefs(JSON.parse(store.get('studyez-sidebar-menu')));
  assert.deepEqual(JSON.parse(store.get('studyez-sidebar-menu')), { order: ['notes', 'today'], hidden: ['notices'] });
});

// 강의 패널 칸 순서(web/src/calendar/panelOrder.ts).
const panel = load(path.join(__dirname, '../src/calendar/panelOrder.ts'), {
  localStorage: { getItem: () => null, setItem() {} },
  window: { dispatchEvent() {}, addEventListener() {}, removeEventListener() {} },
  Event: class {},
});

test('강의 패널: 저장값이 없으면 기본 순서, 모르는·겹친 이름은 버리고 빠진 칸은 끼운다', () => {
  assert.deepEqual(plain(panel.cleanPanelOrder(null)), ['talk', 'prequiz', 'jokbo', 'review', 'reviewTalk', 'stats']);
  assert.deepEqual(plain(panel.cleanPanelOrder(['jokbo', 'talk', 'x', 'jokbo', 'prequiz', 'review', 'reviewTalk', 'stats'])),
    ['jokbo', 'talk', 'prequiz', 'review', 'reviewTalk', 'stats']);
  // 저장값에 없는 칸(나중에 생긴 칸)은 기본 순서의 바로 앞 칸 뒤에.
  assert.deepEqual(plain(panel.cleanPanelOrder(['stats', 'talk', 'prequiz', 'review', 'reviewTalk'])),
    ['stats', 'talk', 'prequiz', 'jokbo', 'review', 'reviewTalk']);
});

test('강의 패널: 옮기기', () => {
  const order = panel.cleanPanelOrder(null);
  assert.deepEqual(plain(panel.movePanelBlock(order, 'jokbo', 0)), ['jokbo', 'talk', 'prequiz', 'review', 'reviewTalk', 'stats']);
  assert.deepEqual(plain(panel.movePanelBlock(order, 'talk', 99)), ['prequiz', 'jokbo', 'review', 'reviewTalk', 'stats', 'talk']);
});
