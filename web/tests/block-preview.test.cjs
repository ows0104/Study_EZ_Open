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
  const context = vm.createContext({ exports: {}, Date });
  vm.runInContext(js, context);
  return context.exports;
}
const { BLOCK_PREVIEW_GAP_MS, blockPreviewTargets, runBlockPreview } = load('calendar/blockPreview.ts');

const lecture = (runId, marks = {}) => ({
  subject: '감염', runId, title: `강의 ${runId}`, professors: [],
  marks: { notesPrev: true, preview: false, prequiz: false, notesCurrent: false, quiz: false, ...marks },
  prequizProgress: null, grabbed: { pre: false, main: false },
});
const entry = (id, date, lectures, startTime = '09:00') => ({
  id, title: id, date, startTime, endTime: '10:00', detail: '', professor: '', category: 'lecture', course: '', lectures, jokboRounds: 0,
});

test('gap between sends is one minute', () => {
  assert.equal(BLOCK_PREVIEW_GAP_MS, 60000);
});

test('targets: this block only, today onward, time order, one row per lecture, status from marks', () => {
  const entries = [
    entry('e5', '2026-12-08', [lecture('05')], '13:00'),
    entry('e4', '2026-12-08', [lecture('04', { preview: true })], '09:00'),
    entry('e1', '2026-12-04', [lecture('01')]),
    entry('e6', '2026-12-09', [lecture('06', { notesPrev: false })]),
    entry('e8', '2026-12-10', [lecture('08', { preview: true, notesPrev: false })]),
    entry('e7', '2026-12-09', [lecture('05')], '15:00'),
    entry('x1', '2026-12-08', [lecture('99')]),
    entry('t0', '2026-12-05', [lecture('03')]),
  ];
  const info = new Map([
    ['e1', { kind: 'lecture', code: '1', block: '감염과 면역' }],
    ['t0', { kind: 'lecture', code: '3', block: '감염과면역' }],
    ['e4', { kind: 'lecture', code: '4', block: '감염과 면역' }],
    ['e5', { kind: 'lecture', code: '5', block: '감염과 면역' }],
    ['e6', { kind: 'practice', code: '실습 1', block: '감염과 면역' }],
    ['e7', { kind: 'lecture', code: '6', block: '감염과 면역' }],
    ['e8', { kind: 'lecture', code: '8', block: '감염과 면역' }],
    ['x1', { kind: 'lecture', code: '1', block: '의학연구' }],
  ]);
  const key = (name) => name.replace(/\s/g, '');
  const targets = blockPreviewTargets(entries, info, '감염과 면역', '2026-12-05', key);
  assert.deepEqual(JSON.parse(JSON.stringify(targets.map((t) => [t.runId, t.status]))), [
    ['03', 'make'],
    ['04', 'remake'],
    ['05', 'make'],
    ['06', 'no-notes'],
    ['08', 'linked'],
  ]);
  assert.equal(targets[0].code, '3');
  assert.equal(blockPreviewTargets(entries, info, '', '2026-12-05').length, 0);
});

function harness(outcomes) {
  const log = [];
  let stopped = false;
  const options = {
    send: async (item) => {
      log.push(`send ${item}`);
      const outcome = outcomes[item];
      if (outcome instanceof Error) throw outcome;
      return outcome ?? { kind: 'sent' };
    },
    wait: async (ms) => { log.push(`wait ${ms}`); },
    stopped: () => stopped,
    report: (r) => log.push(`${r.phase} ${r.index}${r.reason ? ` ${r.reason}` : ''}`),
    now: () => 0,
  };
  return { log, options, stop: () => { stopped = true; } };
}

test('run: waits one minute only after a sent lecture and never after the last', async () => {
  const { log, options } = harness({ b: { kind: 'skipped', reason: '링크 있음' } });
  assert.equal(await runBlockPreview(['a', 'b', 'c'], options), 'done');
  assert.deepEqual(log, [
    'sending 0', 'send a', 'sent 0', 'waiting 0', 'wait 60000',
    'sending 1', 'send b', 'skipped 1 링크 있음',
    'sending 2', 'send c', 'sent 2',
  ]);
});

test('run: a failure stops the run instead of failing every remaining lecture', async () => {
  const { log, options } = harness({ b: new Error('확장 프로그램이 응답하지 않습니다') });
  assert.equal(await runBlockPreview(['a', 'b', 'c'], options), 'failed');
  assert.ok(log.includes('failed 1 확장 프로그램이 응답하지 않습니다'));
  assert.ok(!log.includes('send c'));
});

test('run: stopping during the wait sends nothing more', async () => {
  const h = harness({});
  h.options.wait = async () => { h.log.push('wait'); h.stop(); };
  assert.equal(await runBlockPreview(['a', 'b'], h.options), 'stopped');
  assert.deepEqual(h.log.filter((line) => line.startsWith('send ')), ['send a']);
});
