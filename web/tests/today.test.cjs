const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { createRequire } = require('node:module');
const ts = require('../node_modules/typescript');
const webRequire = createRequire(path.resolve(__dirname, '../package.json'));

// 「오늘」 화면의 줄 계산과 시작 화면 주소(2026-12-06-today-home). 화면 없이 계산만 돌린다.
function modules(globals = {}) {
  const cache = new Map();
  function load(file) {
    file = path.resolve(file);
    if (!path.extname(file)) file += fs.existsSync(file + '.ts') ? '.ts' : '.tsx';
    if (cache.has(file)) return cache.get(file);
    const exports = {};
    cache.set(file, exports);
    const output = ts.transpileModule(fs.readFileSync(file, 'utf8'), {
      compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022, jsx: ts.JsxEmit.ReactJSX },
    }).outputText;
    vm.runInNewContext(output, {
      exports, Date, Intl, console, URLSearchParams, setTimeout: () => 0, ...globals,
      // 화면 설정 저장(preferences.ts)이 계정 저장을 부르는 곳은 비운다 — 계산만 본다.
      require: id => id.endsWith('.css') ? {} : id === './api' ? { api: () => new Promise(() => {}), ApiError: class extends Error {} }
        : id === './supabase' ? { auth: null }
        : id.startsWith('.') ? load(path.resolve(path.dirname(file), id)) : webRequire(id),
    }, { filename: file });
    return exports;
  }
  return name => load(path.resolve(__dirname, '../src', name));
}
const plain = value => JSON.parse(JSON.stringify(value));

const lecture = (runId, extra = {}) => ({ subject: '의학연구 1', runId, title: `강의 ${runId}`, professors: ['김교수'],
  marks: { notesPrev: false, preview: false, prequiz: false, notesCurrent: false, quiz: false }, prequizProgress: null,
  grabbed: { pre: false, main: false }, studyLoaded: true, ...extra });
const entry = (id, date, lectures, extra = {}) => ({ id, title: '의학연구 1', date, startTime: '09:00', endTime: '', detail: `세부 ${id}`,
  professor: '칸 교수', category: 'lecture', course: '의학연구 1', lectures, jokboRounds: 0, ...extra });

test('내일 예습 줄: 내일 강의 중 예습 퀴즈가 올라온 것만, 실습은 뺀다', () => {
  const { previewRows } = modules()('today/plan');
  const quiz = { marks: { notesPrev: false, preview: true, prequiz: true, notesCurrent: false, quiz: false } };
  const entries = [
    entry('a', '2026-12-07', [lecture('r1', { ...quiz, prequizProgress: { answered: 20, total: 20 } })]),
    entry('b', '2026-12-07', [lecture('r2', { ...quiz, prequizProgress: { answered: 8, total: 20 } })]),
    entry('c', '2026-12-07', [lecture('r3')]),
    entry('p', '2026-12-07', [lecture('r4', quiz)]),
    entry('d', '2026-12-08', [lecture('r5', quiz)]),
  ];
  const info = new Map([['p', { kind: 'practice', code: '', block: '' }]]);
  const got = previewRows(entries, info, '2026-12-07');
  assert.equal(got.lectures, 3);
  assert.equal(got.loading, false);
  assert.deepEqual(plain(got.rows.map(r => [r.key, r.answered, r.total, r.done, r.hasConversation])),
    [['의학연구 1/r1', 20, 20, true, true], ['의학연구 1/r2', 8, 20, false, true]]);
  assert.equal(got.rows[0].title, '세부 a');
});

test('내일 예습 줄: 예습 진행을 못 받은 강의가 있으면 불러오는 중', () => {
  const { previewRows } = modules()('today/plan');
  const got = previewRows([entry('a', '2026-12-07', [lecture('r1', { studyLoaded: false })])], new Map(), '2026-12-07');
  assert.equal(got.loading, true);
  assert.equal(got.rows.length, 0);
  assert.equal(previewRows([], new Map(), '2026-12-07').lectures, 0);
});

test('오늘 복습 줄: 안 본 카드가 남은 강의는 한 줄씩, 복습만 남은 강의는 묶는다', () => {
  const { reviewPlan } = modules()('today/plan');
  const row = (runId, date, extra = {}) => ({ key: `s/${runId}`, subject: 's', runId, title: runId, date, mainQuiz: true, ...extra });
  const cards = (newToday, reviewDue) => ({ total: 50, unseen: newToday, recognized: 0, retrieving: 0, retained: 0, reviewDue, newToday });
  const lectures = [row('old1', '2026-12-04'), row('old2', '2026-12-05'), row('zero', '2026-12-05'), row('new', '2026-12-06'),
    row('closed', '2026-12-06', { mainQuiz: false }), row('lab', '2026-12-06', { mainQuiz: false, kind: 'practice' }),
    row('', '2026-12-06', { mainQuiz: false })];
  const progress = new Map([['s/old1', cards(0, 21)], ['s/old2', cards(0, 14)], ['s/zero', cards(0, 0)], ['s/new', cards(34, 5)]]);
  const plan = reviewPlan(lectures, progress, '2026-12-06');
  assert.deepEqual(plain(plan.first.map(r => [r.key, r.fresh, r.due])), [['s/new', 34, 5]]);
  assert.deepEqual(plain(plan.later.map(r => r.key)), ['s/old1', 's/old2']);
  assert.deepEqual([plan.fresh, plan.due, plan.opened, plan.closedToday, plan.failed], [34, 40, 4, 1, false]);
});

test('오늘 복습 줄: 카드 수를 하나도 못 받으면 0장이 아니라 실패, 열린 강의가 없으면 실패도 아니다', () => {
  const { reviewPlan } = modules()('today/plan');
  const open = [{ key: 's/a', subject: 's', runId: 'a', title: 'a', date: '2026-12-05', mainQuiz: true }];
  assert.equal(reviewPlan(open, new Map(), '2026-12-06').failed, true);
  const none = reviewPlan([{ ...open[0], mainQuiz: false }], new Map(), '2026-12-06');
  assert.deepEqual([none.opened, none.failed], [0, false]);
});

test('날짜 글: 학습일 키와 수업 날짜', () => {
  const { dayLabel, lectureDay } = modules()('today/plan');
  assert.equal(dayLabel('2026-12-06'), '12월 6일 일요일');
  assert.equal(lectureDay('2026-12-06', '2026-12-06'), '오늘 수업');
  assert.equal(lectureDay('2026-12-04', '2026-12-06'), '12.4 수업');
});

test('시작 화면: 기본은 오늘, 고르면 그 화면, 옛 캘린더 주소는 늘 캘린더', () => {
  const store = new Map();
  const localStorage = { getItem: key => store.get(key) ?? null, setItem: (key, value) => { store.set(key, value); } };
  const { readStartScreen, rootTarget, startPath } = modules({ localStorage })('today/startScreen');
  assert.equal(readStartScreen(), 'today');
  assert.equal(rootTarget('', readStartScreen()), '/today');
  store.set('studyez-start-screen', 'calendar');
  assert.equal(rootTarget('', readStartScreen()), '/calendar');
  store.set('studyez-start-screen', 'nonsense');
  assert.equal(readStartScreen(), 'today');
  assert.equal(rootTarget('?date=2026-11-29&event=official-1', 'today'), '/calendar?date=2026-11-29&event=official-1');
  assert.equal(rootTarget('?event=x', 'today'), '/calendar?event=x');
  assert.equal(rootTarget('?utm=1', 'today'), '/today');
  assert.equal(startPath('calendar'), '/calendar');
  // 강의 목록도 시작 화면으로 고를 수 있다(2026-12-08-settings-hub).
  store.set('studyez-start-screen', 'study');
  assert.equal(rootTarget('', readStartScreen()), '/study');
  assert.equal(rootTarget('?date=2026-11-29', readStartScreen()), '/calendar?date=2026-11-29');
});
