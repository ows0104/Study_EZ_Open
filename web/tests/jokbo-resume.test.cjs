// 족보 이어풀기 저장·복원(web/src/jokbo/resume.ts, docs/changes/2026-12-01-jokbo-resume).  node --test web/tests/jokbo-resume.test.cjs
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const ts = require('typescript');

function load(file) {
  const js = ts.transpileModule(fs.readFileSync(file, 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  }).outputText;
  const store = new Map();
  const localStorage = {
    getItem: k => (store.has(k) ? store.get(k) : null),
    setItem: (k, v) => store.set(k, String(v)),
    removeItem: k => store.delete(k),
  };
  const context = vm.createContext({ exports: {}, require, localStorage, Date, JSON });
  vm.runInContext(js, context);
  return { ...context.exports, store };
}
const r = load(path.join(__dirname, '../src/jokbo/resume.ts'));
const plain = x => JSON.parse(JSON.stringify(x));
const item = id => ({ id, stem: id, choices: ['a', 'b'], answers: [1] });
const items = ['evA~1', 'evB~1', 'evA~2', 'evB~2'].map(item);
const find = id => items.find(it => it.id === id);

test('저장 → 읽기 → 복원: 위치는 표시까지 고른 결과 수, 표시 전이면 답 화면', () => {
  const results = [
    { item: items[0], verdict: 'correct', picked: [1], band: null, before: null },
    { item: items[1], verdict: 'wrong', picked: [2] },
  ];
  r.writeRun(r.MIX_RUN, r.toSaved(['evA', 'evB'], items, results, true, true));
  const saved = r.readRun(r.MIX_RUN);
  assert.equal(saved.full, true);
  assert.deepEqual(plain(r.runPosition(saved)), { at: 2, total: 4 });
  const got = r.restoreRun(saved, find);
  assert.equal(got.items.length, 4);
  assert.equal(got.shown, true);
  assert.deepEqual(plain(got.results.map(x => [x.item.id, x.band === undefined ? 'none' : x.band])), [['evA~1', null], ['evB~1', 'none']]);
  r.clearRun(r.MIX_RUN);
  assert.equal(r.readRun(r.MIX_RUN), null);
});

test('없어진 문항은 빼고 나머지 결과로 이어 간다', () => {
  const results = [
    { item: items[0], verdict: 'correct', picked: [1], band: null },
    { item: items[1], verdict: 'wrong', picked: [2], band: 'high', before: null },
    { item: items[2], verdict: 'correct', picked: [1], band: 'mid' },
  ];
  const saved = r.parseRun(JSON.stringify({ v: 1, at: 1, ...r.toSaved(['evA', 'evB'], items, results, false, false) }));
  const got = r.restoreRun(saved, id => (id === 'evB~1' ? undefined : find(id)));
  assert.deepEqual(plain(got.items.map(x => x.id)), ['evA~1', 'evA~2', 'evB~2']);
  assert.deepEqual(plain(got.results.map(x => x.item.id)), ['evA~1', 'evA~2']);
  assert.equal(got.shown, false);
});

test('끝까지 푼 판·문항이 하나도 없는 판은 되살리지 않는다', () => {
  const all = items.map(it => ({ item: it, verdict: 'correct', picked: [1], band: null }));
  const done = r.parseRun(JSON.stringify({ v: 1, at: 1, ...r.toSaved(['evA', 'evB'], items, all, false, true) }));
  assert.equal(r.restoreRun(done, find), null);
  const gone = r.parseRun(JSON.stringify({ v: 1, at: 1, ...r.toSaved(['evA'], items, [], false, true) }));
  assert.equal(r.restoreRun(gone, () => undefined), null);
});

test('깨진 값·다른 버전은 없는 것으로', () => {
  assert.equal(r.parseRun('{'), null);
  assert.equal(r.parseRun(JSON.stringify({ v: 2, eventIds: ['a'], items: ['x'], results: [] })), null);
  assert.equal(r.parseRun(JSON.stringify({ v: 1, eventIds: ['a'], items: ['x'], results: [{ id: 'x', verdict: 'maybe', picked: [] }] })), null);
  assert.equal(r.parseRun(JSON.stringify({ v: 1, eventIds: ['a'], items: ['x'], results: [{ id: 'x', verdict: 'wrong', picked: [1], band: 'low' }] })), null);
});

test('같은 강의 묶음은 순서와 무관', () => {
  assert.equal(r.sameEvents(['a', 'b'], ['b', 'a']), true);
  assert.equal(r.sameEvents(['a', 'b'], ['a']), false);
  assert.equal(r.sameEvents(['a', 'b'], ['a', 'c']), false);
});
