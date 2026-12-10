/**
 * 자유 노트 붙여넣기 해석·여러 블록 복사(2026-12-10 사용자 「여러 블럭을 한꺼번에 드래그할 수가 없어」·
 * 「md를 복사해서 붙여넣으면 표의 각 행이 서로 다른 블럭으로 들어가서 표가 안 돼」, docs/changes/2026-12-10-notes-multi-select).
 *   node --test web/tests/notes-blocks.test.cjs
 */
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const ts = require('typescript');

const cache = new Map();
function load(file) {
  if (cache.has(file)) return cache.get(file);
  const js = ts.transpileModule(fs.readFileSync(file, 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  }).outputText;
  const exports = {};
  cache.set(file, exports);
  vm.runInContext(js, vm.createContext({ exports, require: (name) => {
    if (name.startsWith('.')) return load(path.resolve(path.dirname(file), name) + '.ts');
    return require(name);
  } }));
  return exports;
}
const src = path.join(__dirname, '..', 'src', 'notes');
const { parsePaste, parseTable, moveTo } = load(path.join(src, 'blockTree.ts'));
const { pickedRange, blocksToMarkdown, encodeBlocks, decodeBlocks, htmlToMd } = load(path.join(src, 'blockSelect.ts'));

// 사용자가 붙인 표(첫 머리 칸이 비어 있음).
const TABLE = [
  '|       | Pearson Chi-Square     | Cochran-Armitage trend test |',
  '| ----- | ----------------------- | --------------------------- |',
  '| 귀무가설  | 두 변수가 서로 독립이다.        | 선형적 경향이 없다.                |',
  '| 검정 목적 | 연관성 자체                 | 선형적 증가·감소 경향              |',
  '| 결과 해석 | 세 집단의 유병률이 모두 동일하지는 않다. | 통계적으로 유의한 선형적 경향이 있다.      |',
].join('\n');
const ROWS = [
  ['', 'Pearson Chi-Square', 'Cochran-Armitage trend test'],
  ['귀무가설', '두 변수가 서로 독립이다.', '선형적 경향이 없다.'],
  ['검정 목적', '연관성 자체', '선형적 증가·감소 경향'],
  ['결과 해석', '세 집단의 유병률이 모두 동일하지는 않다.', '통계적으로 유의한 선형적 경향이 있다.'],
];
// vm 안에서 만든 배열은 이 쪽 배열과 다른 realm이라 JSON으로 옮겨 비교한다.
const plainRows = (rows) => JSON.parse(JSON.stringify(rows));
const eq = (actual, expected) => assert.deepEqual(plainRows(actual), expected);

test('표만 붙이면 표 하나(예전과 같다)', () => {
  const p = parsePaste(TABLE);
  assert.equal(p.kind, 'table');
  eq(plainRows(p.rows), ROWS);
});

test('앞뒤에 글이 있는 md 표도 행마다 나뉘지 않고 표 블록 하나', () => {
  const p = parsePaste(`## 두 검정 비교\n\n${TABLE}\n\n→ 경향이 있으면 Cochran-Armitage.`);
  assert.equal(p.kind, 'lines');
  eq(p.lines.map((l) => l.type), ['h2', 'text', 'table', 'text', 'text']);
  eq(plainRows(p.lines[2].rows), ROWS);
});

test('행 사이 빈 줄·앞뒤 | 없는 GFM 표·글자 \\| 도 표로', () => {
  const spaced = TABLE.split('\n').join('\n\n');
  eq(plainRows(parseTable(spaced)), ROWS);
  const p = parsePaste('메모\na | b\n--|--\n1 | x \\| y');
  eq(p.lines.map((l) => l.type), ['text', 'table']);
  eq(plainRows(p.lines[1].rows), [['a', 'b'], ['1', 'x | y']]);
});

test('표 두 개가 빈 줄로 떨어져 있으면 따로', () => {
  const p = parsePaste('| a | b |\n|---|---|\n| 1 | 2 |\n\n| c | d |\n|---|---|\n| 3 | 4 |');
  eq(p.lines.filter((l) => l.type === 'table').map((l) => l.rows.length), [2, 2]);
});

test('|가 든 그냥 글·구분선은 표가 아니다', () => {
  const p = parsePaste('a | b 는 or\n---\n끝');
  eq(p.lines.map((l) => l.type), ['text', 'divider', 'text']);
});

const blocks = [
  { id: 'a', type: 'h2', html: '비교' },
  { id: 'b', type: 'bullet', html: '<b>굵게</b> &amp; 글' },
  { id: 'c', type: 'todo', html: '하위 할 일', indent: 1, checked: true },
  { id: 'd', type: 'number', html: '하나' },
  { id: 'e', type: 'table', html: '', rows: [['x', 'y|z'], ['1', '2']], header: true },
  { id: 'f', type: 'toggle', html: '접힘', open: false },
  { id: 'g', type: 'text', html: '숨은 하위', indent: 1 },
  { id: 'h', type: 'text', html: '끝' },
];

test('고른 범위는 화면 순서로 앞뒤 상관없이, 마지막 블록의 하위(접힌 것 포함)까지', () => {
  eq(pickedRange(blocks, 'd', 'b'), [1, 4]);
  eq(pickedRange(blocks, 'f', 'f'), [5, 7]);
  eq(pickedRange(blocks, 'b', 'b'), [1, 3]);
  assert.equal(pickedRange(blocks, 'zz', 'b'), null);
});

test('복사한 md는 같은 블록으로 다시 붙는다(표 포함)', () => {
  const md = blocksToMarkdown(blocks);
  assert.equal(md.split('\n')[1], '- **굵게** & 글');
  assert.equal(md.split('\n')[2], '  - [x] 하위 할 일');
  const p = parsePaste(md);
  eq(p.lines.map((l) => [l.type, l.indent]), [
    ['h2', 0], ['bullet', 0], ['todo', 1], ['number', 0], ['table', 0], ['bullet', 0], ['text', 1], ['text', 0],
  ]);
  eq(plainRows(p.lines[4].rows), [['x', 'y|z'], ['1', '2']]);
});

test('행마다 따로 든 옛 표 줄을 골라 복사하면 md로는 표가 된다', () => {
  const old = TABLE.split('\n').map((line, k) => ({ id: `r${k}`, type: 'text', html: line.replace(/&/g, '&amp;') }));
  const p = parsePaste(blocksToMarkdown(old));
  assert.equal(p.kind, 'table');
  eq(plainRows(p.rows), ROWS);
});

test('블록 그대로 복사: 같은 노트면 사진도, 다른 노트면 사진은 뺀다. 들여쓰기는 붙일 자리에 맞춘다', () => {
  const list = [
    { id: 'p', type: 'image', html: '', image: 'img1', indent: 2 },
    { id: 'q', type: 'callout', html: '<span style="color: #c13f37">빨강</span>', indent: 2 },
    { id: 'r', type: 'text', html: '하위', indent: 3 },
  ];
  const packed = encodeBlocks('note1', list);
  const same = decodeBlocks(packed, 'note1', 0);
  eq(same.map((b) => [b.type, b.indent ?? 0]), [['image', 0], ['callout', 0], ['text', 1]]);
  assert.equal(same[1].html, list[1].html);
  const other = decodeBlocks(packed, 'note2', 1);
  eq(other.map((b) => [b.type, b.indent ?? 0]), [['callout', 1], ['text', 2]]);
  assert.ok(same.every((b) => !('id' in b)));
  assert.equal(decodeBlocks('{"v":1,"blocks":[{"type":"script"}]}', 'n', 0), null);
  assert.equal(decodeBlocks('not json', 'n', 0), null);
});

test('여러 블록 함께 끌어 옮기기', () => {
  const next = moveTo(blocks, 1, 'h', true, 4);
  eq(next.map((b) => b.id), ['a', 'e', 'f', 'g', 'h', 'b', 'c', 'd']);
  assert.equal(moveTo(blocks, 1, 'c', true, 4), null);
});

test('HTML → md: 엔티티·줄바꿈', () => {
  assert.equal(htmlToMd('a&nbsp;&lt;b&gt;<br>c&#8203;'), 'a <b> c');
  assert.equal(htmlToMd('x<br>y', true), 'x\ny');
});
