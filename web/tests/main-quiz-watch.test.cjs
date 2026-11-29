const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const ts = require('typescript');

function load(file) {
  const source = fs.readFileSync(path.join(__dirname, '../src', file), 'utf8');
  const js = ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  }).outputText;
  const context = vm.createContext({ exports: {}, require: () => ({}), Date });
  vm.runInContext(js, context);
  return context.exports;
}
const { mainQuizLine, finishClock } = load('jobProgress.ts');
const alive = { lastSeen: new Date().toISOString() };
const job = (extra) => ({ kind: 'bank', state: 'running', stage: '검토·수정 묶음 2/5', stageIndex: 5, stageTotal: 10,
  elapsedSeconds: 2700, stageSeconds: 300, etaSeconds: 1500, force: false, resumeAt: '', ...extra });
const readAt = new Date(2026, 10, 29, 17, 22, 0).getTime();

test('running: the time-sized step and a clock time, not a countdown', () => {
  assert.equal(mainQuizLine(job(), alive, readAt), '만드는 중 · 검토·수정 묶음 2/5 (5/10단계) · 17:47쯤 끝');
  assert.equal(mainQuizLine(job({ force: true }), alive, readAt), '다시 만드는 중 · 검토·수정 묶음 2/5 (5/10단계) · 17:47쯤 끝');
});

test('no estimate means no time, and past midnight says tomorrow', () => {
  assert.equal(mainQuizLine(job({ etaSeconds: 0 }), alive, readAt), '만드는 중 · 검토·수정 묶음 2/5 (5/10단계)');
  const late = new Date(2026, 10, 29, 23, 50, 0).getTime();
  assert.equal(finishClock(job(), late), '내일 00:15');
});

test('a stopped runner, a queue, and a held line read as before', () => {
  assert.equal(mainQuizLine(job(), null, readAt), '검토·수정 묶음 2/5 (5/10단계)에서 멈춰 있습니다');
  assert.equal(mainQuizLine(job({ state: 'queued', stage: '' }), alive, readAt), '차례를 기다리는 중');
  assert.equal(mainQuizLine(job({ state: 'queued', stage: '' }), null, readAt), '');
  assert.equal(mainQuizLine(job({ state: 'held' }), alive, readAt), '');
});
