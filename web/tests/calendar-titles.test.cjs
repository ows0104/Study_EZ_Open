// 캘린더 칸 제목·번호(2026-11-29 사용자 「강의 앞에 숫자가 일부는 붙어있고, 일부는 빠져있어」).
// 시간표 원본의 실제 칸으로 확인한다: 제목이 과목·회차인 블럭(감염과 면역·감염의 기초)은 그대로,
// 제목이 강의 이름인 블럭(생식·성장·발달 1)은 제목+세부 뒷줄이고 강의 칸 모두 번호가 붙는다.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { createRequire } = require('node:module');
const ts = require('../node_modules/typescript');
const webRequire = createRequire(path.resolve(__dirname, '../package.json'));

function load(file, cache = new Map()) {
  file = path.resolve(file);
  if (!path.extname(file)) file += fs.existsSync(file + '.ts') ? '.ts' : '.tsx';
  if (cache.has(file)) return cache.get(file);
  const exports = {};
  cache.set(file, exports);
  const output = ts.transpileModule(fs.readFileSync(file, 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022, jsx: ts.JsxEmit.ReactJSX },
  }).outputText;
  vm.runInNewContext(output.replace(/import\.meta\.env/g, '({})'), {
    exports, Date, Intl, console,
    require: id => id.endsWith('.css') ? {} : id.startsWith('.') ? load(path.resolve(path.dirname(file), id), cache) : webRequire(id),
  }, { filename: file });
  return exports;
}

const src = path.join(__dirname, '../src');
const { entryTitle, displayInfo } = load(path.join(src, 'calendar/kinds.ts'));
const { toCalendarEntries } = load(path.join(src, 'calendar/entries.ts'));
const { course_from_title } = { course_from_title: t => t.normalize('NFC').replace(/\s*\d{1,3}\s*$/, '').trim() };

// 서버 seed-timetable처럼 course가 없으면 제목에서 회차를 뗀 것을 쓴다(server/app/naming.py).
const raw = JSON.parse(fs.readFileSync(path.join(__dirname, '../../data/timetable/2026_본1_2학기_시간표.json'), 'utf8'))
  .map(e => ({ ...e, course: e.course || course_from_title(e.title), lectures: [], slot: null }));
const entries = toCalendarEntries(raw);
const infos = displayInfo(raw);

/** 칸에 보이는 글: 번호표(있으면) + 제목. EventChip과 같은 규칙. */
function shown(entry) {
  const info = infos.get(entry.id);
  const { title, numbered } = entryTitle(entry);
  const code = info && numbered && info.kind !== 'exam' && info.kind !== 'other' ? info.code : '';
  return code ? `${code} ${title}` : title;
}
const on = (date, start) => shown(entries.find(e => e.date === date && e.startTime === start && !/임상의학입문/.test(e.title)));

test('제목이 강의 이름인 블럭: 세부 뒷줄을 잇고 번호를 모두 붙인다', () => {
  assert.equal(on('2026-11-30', '09:00'), '1 개체 발생의 시작 - 생식자 발생');
  assert.equal(on('2026-11-30', '10:00'), '2 발생 1~2주');
  assert.equal(on('2026-11-30', '16:00'), '7 유전질환의 유전양식(I) 멘델성 유전질환');
  assert.equal(on('2026-12-02', '13:00'), '13 유전질환의 검사법 염색체/microarray/NGS');
  assert.equal(on('2026-12-02', '14:00'), '14 유전질환의 조기진단과 유전상담');
  assert.equal(on('2026-12-03', '15:00'), '18 흔한 유전질환');
  // TBL은 번호표가 말하고 세부(괄호 주제)는 그대로다.
  assert.equal(on('2026-12-03', '09:00'), 'TBL 1 (가계도 분석과 위험도 계산)');
});

test('생식·성장·발달 1 강의 칸은 전부 번호가 있다', () => {
  const block = entries.filter(e => e.course === '생식·성장·발달 1' && e.category === 'lecture' && !/TBL/.test(e.title));
  assert.equal(block.length, 18);
  for (const entry of block) assert.match(shown(entry), /^\d+ /, entry.title);
});

test('제목이 과목·회차인 블럭은 예전과 같다', () => {
  assert.equal(on('2026-11-23', '09:00'), '1 면역약리학');
  const kiseng = entries.find(e => e.date === '2026-09-01' && e.title === '감염의 기초' && e.detail === '장내 선충증');
  assert.match(shown(kiseng), /^\d+ 장내 선충증$/);
  // 과목 이름뿐인 칸은 번호 없이 제목.
  const intro = entries.find(e => e.date === '2026-12-01' && e.title === '임상의학입문 1');
  assert.equal(shown(intro), '임상의학입문 1');
});

test('강의 목록용 lectureName: 시간표가 강의 이름을 말할 때만', () => {
  const plain = { title: '감염과 면역 49', course: '감염과 면역', detail: '', category: 'lecture' };
  assert.equal(entryTitle(plain).lectureName, '');
  assert.equal(entryTitle({ ...plain, detail: '감염학) 면역약리학' }).lectureName, '면역약리학');
  assert.equal(entryTitle({ title: '집단유전학', course: '생식·성장·발달 1', detail: '', category: 'lecture' }).lectureName, '집단유전학');
  // 영상 머리표뿐인 세부도 번호표는 붙인다(예전 동작).
  assert.equal(entryTitle({ title: '감염과 면역 TBL', course: '감염과 면역', detail: '<동영상 강의 시청>', category: 'lecture' }).numbered, true);
});

test('EventChip이 그리는 글', () => {
  const React = webRequire('react');
  const { renderToStaticMarkup } = webRequire('react-dom/server');
  const { EventChip } = load(path.join(src, 'calendar/EventChip.tsx'));
  const text = entry => renderToStaticMarkup(React.createElement(EventChip, {
    entry, info: infos.get(entry.id), compact: true, onOpen() {}, active: false, showLearning: false,
  })).replace(/<[^>]+>/g, '');
  const first = entries.find(e => e.date === '2026-11-30' && e.startTime === '09:00');
  assert.equal(text(first), '1개체 발생의 시작 - 생식자 발생');
  const genetics = entries.find(e => e.date === '2026-12-02' && e.startTime === '15:00');
  assert.equal(text(genetics), '15집단유전학');
});
