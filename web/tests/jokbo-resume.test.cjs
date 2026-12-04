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
  const context = vm.createContext({ exports: {}, require, localStorage, Date, JSON, setTimeout, clearTimeout });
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

// ─────────────── 서버 동기화(docs/changes/2026-12-02-jokbo-run-sync)

function fakeRemote(server = new Map()) {
  const calls = [];
  return {
    server, calls, fail: false, onGet: null,
    async get(slot) { calls.push(['get', slot]); if (this.fail) throw new Error('down'); if (this.onGet) this.onGet(); return server.get(slot) ?? null; },
    async put(slot, run) { calls.push(['put', slot]); if (this.fail) throw new Error('down'); server.set(slot, JSON.parse(JSON.stringify(run))); },
    async del(slot) { calls.push(['del', slot]); if (this.fail) throw new Error('down'); server.delete(slot); },
  };
}
const saved = (n, at = 1) => ({ v: 1, eventIds: ['evA'], items: ['evA~1', 'evA~2', 'evA~3'], shown: false, full: true, at,
  results: items.slice(0, n).map(it => ({ id: it.id, verdict: 'correct', picked: [1], band: null })) });
const mark = key => r.store.get('jokbo-run-sync:' + key) ?? null;
const reset = () => { r.store.clear(); };

test('저장: 로컬 바로·서버는 보낸 뒤 synced, 끝나면 서버에서도 지움', async () => {
  reset(); const remote = fakeRemote(); r.setRunRemote(remote);
  r.saveRun(r.MIX_RUN, r.toSaved(['evA'], items, [], false, true));
  assert.equal(mark(r.MIX_RUN), 'put');
  await r.pushRun(r.MIX_RUN);
  assert.equal(mark(r.MIX_RUN), 'synced');
  assert.deepEqual(plain(remote.server.get('mix').items), ['evA~1', 'evB~1', 'evA~2', 'evB~2']);
  r.dropRun(r.MIX_RUN);
  await new Promise(res => setImmediate(res));
  assert.equal(remote.server.has('mix'), false);
  assert.equal(r.readRun(r.MIX_RUN), null);
  assert.equal(mark(r.MIX_RUN), null);
});

test('읽기: synced면 서버 판이 정본(다른 기기에서 더 푼 판), 서버에 없으면 지움', async () => {
  reset(); const remote = fakeRemote(new Map([['mix', saved(2, 9)]])); r.setRunRemote(remote);
  r.store.set(r.MIX_RUN, JSON.stringify(saved(1, 5))); r.store.set('jokbo-run-sync:' + r.MIX_RUN, 'synced');
  const got = await r.syncRun(r.MIX_RUN);
  assert.equal(got.results.length, 2);
  assert.equal(r.readRun(r.MIX_RUN).results.length, 2);
  remote.server.delete('mix');
  assert.equal(await r.syncRun(r.MIX_RUN), null);
  assert.equal(r.readRun(r.MIX_RUN), null);
});

test('읽기: put이면 이 기기 판이 정본이고 다시 보낸다, 서버를 못 읽으면 로컬 판', async () => {
  reset(); const remote = fakeRemote(new Map([['mix', saved(1, 1)]])); r.setRunRemote(remote);
  r.store.set(r.MIX_RUN, JSON.stringify(saved(2, 5))); r.store.set('jokbo-run-sync:' + r.MIX_RUN, 'put');
  assert.equal((await r.syncRun(r.MIX_RUN)).results.length, 2);
  await new Promise(res => setImmediate(res));
  assert.equal(remote.server.get('mix').results.length, 2);
  assert.equal(mark(r.MIX_RUN), 'synced');
  remote.fail = true;
  assert.equal((await r.syncRun(r.MIX_RUN)).results.length, 2);
});

test('읽기: #303 때 이 브라우저에만 둔 판은 서버에 올린다, 지운 것을 못 알렸으면 다시 지운다', async () => {
  reset(); const remote = fakeRemote(); r.setRunRemote(remote);
  r.store.set(r.MIX_RUN, JSON.stringify(saved(1)));
  assert.equal((await r.syncRun(r.MIX_RUN)).results.length, 1);
  await new Promise(res => setImmediate(res));
  assert.equal(remote.server.get('mix').results.length, 1);
  remote.fail = true; r.dropRun(r.MIX_RUN);
  await new Promise(res => setImmediate(res));
  assert.equal(mark(r.MIX_RUN), 'delete');
  remote.fail = false;
  assert.equal(await r.syncRun(r.MIX_RUN), null);
  assert.equal(remote.server.has('mix'), false);
  assert.equal(mark(r.MIX_RUN), null);
});

test('읽는 사이 이 기기에서 저장하면 서버 값을 버린다', async () => {
  reset(); const remote = fakeRemote(new Map([['event:evA', saved(1, 1)]])); r.setRunRemote(remote);
  const key = r.eventRun('evA');
  r.store.set(key, JSON.stringify(saved(1, 1))); r.store.set('jokbo-run-sync:' + key, 'synced');
  remote.onGet = () => r.saveRun(key, r.toSaved(['evA'], items.slice(0, 3), [], false, true));
  const got = await r.syncRun(key);
  assert.equal(got.results.length, 0);
  assert.equal(mark(key), 'put');
  assert.deepEqual(plain(remote.calls.map(c => c[0])), ['get']);
  await r.pushRun(key);
  assert.equal(remote.server.get('event:evA').results.length, 0);
  r.setRunRemote(null);
});
