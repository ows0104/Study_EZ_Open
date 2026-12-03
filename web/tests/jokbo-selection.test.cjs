// 족보 진입 화면의 범위 고르기와 채점(web/src/jokbo/selection.ts).  node --test web/tests/jokbo-selection.test.cjs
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
  const context = vm.createContext({ exports: {}, require });
  vm.runInContext(js, context);
  return context.exports;
}
const sel = load(path.join(__dirname, '../src/jokbo/selection.ts'));
// vm 안에서 만든 배열은 프로토타입이 달라 deepStrictEqual이 같다고 보지 않는다.
const plain = (x) => JSON.parse(JSON.stringify(x));

const item = (id, yearLabel, extra = {}) => ({ id, yearLabel, choices: ['a', 'b', 'c', 'd', 'e'], answers: [2],
  answerMode: 'one_of', answerStatus: 'key', ...extra });
const doc = {
  lecture: { eventId: 'e' },
  sections: [
    { kind: 'same', professors: ['방예지'], years: ['2025'], itemIds: ['s1'] },
    { kind: 'other', professors: ['김현제'], years: ['2023'], itemIds: ['o1'] },
    { kind: 'other', professors: ['석승혁'], years: ['2022', '2020'], itemIds: ['o2', 'o3', 'o4'] },
  ],
  items: [item('s1', '2025'), item('o1', '2023'), item('o2', '2022'), item('o3', '2020'), item('o4', '2020')],
};

test('다른 교수 연도는 「연도 교수」 버튼 하나씩, 최신부터', () => {
  const ys = sel.otherYears(doc);
  assert.deepEqual(plain(ys.map(y => y.label)), ['2023 김현제', '2022 석승혁', '2020 석승혁']);
  assert.deepEqual(plain(ys[2].itemIds), ['o3', 'o4']);
});

test('같은 교수만 / 다른 교수까지 + 고른 연도', () => {
  assert.deepEqual(plain(sel.pickItems(doc, 'same', new Set()).map(i => i.id)), ['s1']);
  const keys = sel.otherYears(doc).map(y => y.key);
  assert.deepEqual(plain(sel.pickItems(doc, 'more', new Set(keys)).map(i => i.id)), ['s1', 'o1', 'o2', 'o3', 'o4']);
  assert.deepEqual(plain(sel.pickItems(doc, 'more', new Set([keys[2]])).map(i => i.id)), ['s1', 'o3', 'o4']);
  // 「다른 교수까지」에서 연도를 다 끄면 같은 교수 문항만 남는다
  assert.deepEqual(plain(sel.pickItems(doc, 'more', new Set()).map(i => i.id)), ['s1']);
});

test('같은 교수 문항이 없으면 처음부터 다른 교수까지, 미상은 「교수 미상」', () => {
  const cbl = { ...doc, sections: [{ kind: 'unknown', professors: [], years: ['2025'], itemIds: ['s1'] }], items: [item('s1', '2025')] };
  assert.equal(sel.defaultScope(cbl), 'more');
  assert.equal(sel.defaultScope(doc), 'same');
  assert.equal(sel.otherYears(cbl)[0].label, '2025 교수 미상');
});

test('채점: one_of·all_of·전원 정답·답 없음', () => {
  assert.equal(sel.grade(item('x', '2025'), [2]), 'correct');
  assert.equal(sel.grade(item('x', '2025'), [3]), 'wrong');
  assert.equal(sel.grade(item('x', '2025', { answers: [3, 5], answerStatus: 'key-multiple' }), [5]), 'correct');
  const allOf = item('x', '2025', { answers: [3, 5], answerMode: 'all_of' });
  assert.equal(sel.needed(allOf), 2);
  assert.equal(sel.grade(allOf, [3]), 'wrong');
  assert.equal(sel.grade(allOf, [5, 3]), 'correct');
  assert.equal(sel.grade(item('x', '2025', { answers: [], answerStatus: 'all-correct' }), [1]), 'correct');
  assert.equal(sel.grade(item('x', '2025', { answers: [], answerStatus: 'missing' }), [1]), 'ungraded');
});

test('합친 문제는 나온 해 어느 버튼에서든 한 번만, 변형은 이어서', () => {
  const d = {
    lecture: { eventId: 'e' },
    sections: [{ kind: 'other', professors: ['김동현'], years: ['2022', '2021', '2020'], itemIds: ['m', 'v2', 'x', 'v1'] }],
    items: [
      item('m', '2022', { years: ['2022', '2020'] }),
      { ...item('v2', '2021', { variantGroup: 'g' }), choices: ['a', 'b', 'c', 'd', 'NEW'] },
      item('x', '2021'),
      item('v1', '2020', { variantGroup: 'g' }),
    ],
  };
  const ys = sel.otherYears(d);
  assert.deepEqual(plain(ys.map(y => [y.label, y.itemIds])), [
    ['2022 김동현', ['m']], ['2021 김동현', ['v2', 'x']], ['2020 김동현', ['m', 'v1']]]);
  const all = sel.pickItems(d, 'more', new Set(ys.map(y => y.key)));
  assert.deepEqual(plain(all.map(i => i.id)), ['m', 'v2', 'v1', 'x']);
  assert.deepEqual(plain(sel.changedChoices(all[2], all[1])), [4]);
  assert.deepEqual(plain(sel.changedChoices(all[3], all[2])), []);
  // 2020 버튼만 골라도 합친 문제가 들어간다
  assert.deepEqual(plain(sel.pickItems(d, 'more', new Set([ys[2].key])).map(i => i.id)), ['m', 'v1']);
});

test('오래된 해부터: 교수 구분 없이 연도 오름차순, 같은 해는 원래 순서, 변형은 이어서', () => {
  const y = (id, label, extra = {}) => item(id, label, { year: Number(label), ...extra });
  const d = {
    lecture: { eventId: 'e' },
    sections: [
      { kind: 'same', professors: ['방예지'], years: ['2025', '2019'], itemIds: ['s1', 's2', 's3'] },
      { kind: 'other', professors: ['김현제'], years: ['2023', '2019'], itemIds: ['o1', 'o2', 'v2', 'v1'] },
    ],
    items: [y('s1', '2025'), y('s2', '2019'), y('s3', '2019'), y('o1', '2023'), y('o2', '2019'),
      y('v2', '2023', { variantGroup: 'g' }), y('v1', '2019', { variantGroup: 'g' })],
  };
  const keys = new Set(sel.otherYears(d).map(k => k.key));
  assert.deepEqual(plain(sel.pickItems(d, 'more', keys).map(i => i.id)), ['s1', 's2', 's3', 'o1', 'v2', 'v1', 'o2']);
  assert.deepEqual(plain(sel.pickItems(d, 'more', keys, 'old').map(i => i.id)), ['s2', 's3', 'o2', 'v1', 'v2', 'o1', 's1']);
  assert.deepEqual(plain(sel.pickItems(d, 'same', keys, 'old').map(i => i.id)), ['s2', 's3', 's1']);
});

test('같은 교수도 연도별로 고른다(2026-12-03)', () => {
  const d = {
    lecture: { eventId: 'e' },
    sections: [
      { kind: 'same', professors: ['방예지'], years: ['2025', '2023'], itemIds: ['s1', 's2', 'm'] },
      { kind: 'other', professors: ['김현제'], years: ['2021'], itemIds: ['o1'] },
    ],
    items: [item('s1', '2025'), item('s2', '2023'), item('m', '2025', { years: ['2025', '2023'] }), item('o1', '2021')],
  };
  const ss = sel.sameYears(d);
  assert.deepEqual(plain(ss.map(y => [y.label, y.itemIds])), [['2025', ['s1', 'm']], ['2023', ['s2', 'm']]]);
  // 다른 교수 키와 섞이지 않는다
  assert.ok(ss.every(y => y.key.startsWith('same|')));
  const others = new Set(sel.otherYears(d).map(y => y.key));
  const only = (k) => new Set([ss[k].key]);
  assert.deepEqual(plain(sel.pickItems(d, 'same', others, 'new', only(1)).map(i => i.id)), ['s2', 'm']);
  assert.deepEqual(plain(sel.pickItems(d, 'more', others, 'new', only(0)).map(i => i.id)), ['s1', 'm', 'o1']);
  assert.deepEqual(plain(sel.pickItems(d, 'same', others, 'new', new Set()).map(i => i.id)), []);
  // 다 켜거나 안 넘기면 같은 교수 전부(모아풀기)
  assert.deepEqual(plain(sel.pickItems(d, 'same', others).map(i => i.id)), ['s1', 's2', 'm']);
  assert.deepEqual(plain(sel.pickItems(d, 'same', others, 'new', new Set(ss.map(y => y.key))).map(i => i.id)), ['s1', 's2', 'm']);
});
