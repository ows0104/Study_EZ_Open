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

// 의학연구 1 (2026-12-08 사용자: 「필기는 1시간 단위」, 「연구계획서 작성법…은 실습 강의가 아니야」,
// 「연구 설계인지, 통계인지도 제목에 넣지 말고, 감염과 면역 1차에서 미생물학, 감염학 넣은 것처럼 아래에」).
const research = entries.filter(e => e.course === '의학연구 1');
const at = (date, start) => research.find(e => e.date === date && e.startTime === start);

test('의학연구 1: 2시간 통강은 1시간 칸 둘', () => {
  for (const [date, start] of [['2026-12-08', '13:00'], ['2026-12-08', '15:00'], ['2026-12-09', '10:00'],
    ['2026-12-09', '13:00'], ['2026-12-09', '15:00'], ['2026-12-10', '09:00']]) {
    const first = at(date, start);
    const next = `${String(Number(start.slice(0, 2)) + 1).padStart(2, '0')}:00`;
    const second = at(date, next);
    assert.equal(first.endTime, `${start.slice(0, 2)}:50`);
    assert.ok(second, `${date} ${next}`);
    // 사용자 12-08 「1,2 이런식으로 구별은 해야할듯」 — 작년 필기 이름처럼 끝에 1·2.
    assert.match(entryTitle(first).title, / 1$/);
    assert.equal(entryTitle(second).title, entryTitle(first).title.replace(/ 1$/, ' 2'));
  }
  // 연구계획서 작성법은 작년·올해 모두 필기 하나라 2시간 칸 그대로다.
  assert.equal(at('2026-12-08', '10:00').endTime, '11:50');
});

test('의학연구 1: 연구계획서 작성법은 강의, 실습 번호는 학생 주도 연구 실습부터', () => {
  assert.equal(infos.get(at('2026-12-08', '10:00').id).kind, 'lecture');
  assert.equal(infos.get(at('2026-12-10', '11:00').id).code, '실습 1');
  assert.equal(infos.get(at('2026-12-17', '09:00').id).code, '실습 9');
});

test('의학연구 1: 연구설계·통계는 제목이 아니라 분야 줄', () => {
  assert.deepEqual(
    [entryTitle(at('2026-12-07', '10:00')).subject, entryTitle(at('2026-12-07', '10:00')).title],
    ['연구설계', '사례군연구, 단면연구, 생태학적연구']);
  assert.deepEqual(
    [entryTitle(at('2026-12-08', '14:00')).subject, entryTitle(at('2026-12-08', '14:00')).title],
    ['통계', 'T검정과 분산분석(모수/비모수 분석) 2']);
  assert.deepEqual(
    [entryTitle(at('2026-12-15', '09:00')).subject, entryTitle(at('2026-12-15', '09:00')).title],
    ['통계', '연구대상수 산출']);
  for (const entry of research) assert.doesNotMatch(shown(entry), /연구설계-|통계강의-/, `${entry.date} ${entry.startTime}`);
  // 번호는 그대로 붙는다.
  assert.match(shown(at('2026-12-07', '10:00')), /^\d+ 사례군연구/);
});
