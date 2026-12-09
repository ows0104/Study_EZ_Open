// 「내 메모」 마크다운 해석(web/src/bank/memoMarkdown.ts).  node --test web/tests/memo-markdown.test.cjs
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
const md = load(path.join(__dirname, '../src/bank/memoMarkdown.ts'));
// vm 안에서 만든 값은 프로토타입이 달라 deepStrictEqual이 같다고 보지 않는다.
const parse = (text) => JSON.parse(JSON.stringify(md.parseMemo(text)));
const inline = (text) => JSON.parse(JSON.stringify(md.parseInline(text)));
const T = (v) => ({ t: 'text', v });

test('마크다운을 안 쓴 옛 메모: 문단 하나, 줄바꿈은 줄 그대로', () => {
  assert.deepEqual(parse('선지 3이 헷갈림\n다음에 다시'), [{ t: 'paragraph', lines: [[T('선지 3이 헷갈림')], [T('다음에 다시')]] }]);
  assert.deepEqual(parse('첫 문단\n\n\n둘째 문단').map(b => b.t), ['paragraph', 'paragraph']);
  assert.deepEqual(parse(''), []);
  assert.deepEqual(parse('  \n\n'), []);
});

test('제목은 #과 빈칸이 있어야 한다', () => {
  assert.deepEqual(parse('# 큰 제목\n### 작은 제목 ##'), [
    { t: 'heading', level: 1, c: [T('큰 제목')] }, { t: 'heading', level: 3, c: [T('작은 제목')] }]);
  assert.equal(parse('#해시태그')[0].t, 'paragraph');
  assert.equal(parse('####### 일곱')[0].t, 'paragraph');
});

test('굵게·기울임·취소선·코드', () => {
  assert.deepEqual(inline('**굵게** *기울임* ~~취소~~ `코드`'), [
    { t: 'strong', c: [T('굵게')] }, T(' '), { t: 'em', c: [T('기울임')] }, T(' '), { t: 'del', c: [T('취소')] }, T(' '), { t: 'code', v: '코드' }]);
  assert.deepEqual(inline('**굵은 *안쪽* 글**'), [{ t: 'strong', c: [T('굵은 '), { t: 'em', c: [T('안쪽')] }, T(' 글')] }]);
  assert.deepEqual(inline('`**그대로**`'), [{ t: 'code', v: '**그대로**' }]);
  assert.deepEqual(inline('``a ` b``'), [{ t: 'code', v: 'a ` b' }]);
});

test('기호가 글자로 남아야 하는 자리', () => {
  // 곱하기·별표 하나, 낱말 가운데 밑줄, 닫히지 않은 표시.
  for (const plain of ['2 * 3 * 4', 'CD4+ * 세포', 'snake_case_name', 'HLA_B27', '**닫히지 않음', '5 ~ 10 mg', 'a < b > c']) {
    assert.deepEqual(inline(plain), [T(plain)], plain);
  }
  assert.deepEqual(inline('\\*별표\\* \\# 샵'), [T('*별표* # 샵')]);
});

test('링크: http·https·mailto만, 나머지는 글자', () => {
  assert.deepEqual(inline('[강의록](https://example.com/a?b=1)'), [{ t: 'link', href: 'https://example.com/a?b=1', c: [T('강의록')] }]);
  assert.deepEqual(inline('<https://example.com>'), [{ t: 'link', href: 'https://example.com', c: [T('https://example.com')] }]);
  assert.deepEqual(inline('참고 https://example.com/x. 끝'), [T('참고 '), { t: 'link', href: 'https://example.com/x', c: [T('https://example.com/x')] }, T('. 끝')]);
  // 그림은 불러오지 않고 링크로만.
  assert.deepEqual(inline('![그림](https://example.com/a.png)'), [{ t: 'link', href: 'https://example.com/a.png', c: [T('그림')] }]);
  for (const bad of ['[x](javascript:alert(1))', '[x](data:text/html,hi)', '[x](/api/me)', '[x](JaVaScRiPt:alert(1))']) {
    assert.ok(inline(bad).every(node => node.t !== 'link'), bad);
  }
});

test('목록: 들여쓴 하위 목록, 번호 목록의 시작 번호, 할 일', () => {
  const [list] = parse('- 하나\n- 둘\n  - 둘의 하나\n  - 둘의 둘\n- 셋');
  assert.equal(list.t, 'list');
  assert.equal(list.ordered, false);
  assert.equal(list.items.length, 3);
  assert.deepEqual(list.items[1].blocks.map(b => b.t), ['paragraph', 'list']);
  assert.equal(list.items[1].blocks[1].items.length, 2);

  const [ordered] = parse('3. 셋\n4. 넷');
  assert.deepEqual([ordered.ordered, ordered.start, ordered.items.length], [true, 3, 2]);

  const [tasks] = parse('- [ ] 할 일\n- [x] 한 일');
  assert.deepEqual(tasks.items.map(item => item.checked), [false, true]);
  assert.deepEqual(tasks.items[0].blocks, [{ t: 'paragraph', lines: [[T('할 일')]] }]);

  // 종류가 바뀌면 다른 목록이다. 빈 줄을 사이에 둔 항목은 한 목록이다.
  assert.deepEqual(parse('- 가\n1. 나').map(b => b.t), ['list', 'list']);
  assert.equal(parse('- 가\n\n- 나')[0].items.length, 2);
  // 빈칸 없는 -는 목록이 아니다.
  assert.equal(parse('-5도')[0].t, 'paragraph');
});

test('문단은 다른 묶음이 시작되면 끊긴다', () => {
  assert.deepEqual(parse('설명\n- 항목\n끝').map(b => b.t), ['paragraph', 'list', 'paragraph']);
  assert.deepEqual(parse('위\n---\n아래').map(b => b.t), ['paragraph', 'hr', 'paragraph']);
});

test('인용·코드 블록·가로줄', () => {
  assert.deepEqual(parse('> 첫 줄\n> 둘째 줄'), [{ t: 'quote', blocks: [{ t: 'paragraph', lines: [[T('첫 줄')], [T('둘째 줄')]] }] }]);
  assert.deepEqual(parse('```js\nconst a = "**x**";\n  # 제목 아님\n```\n뒤'), [
    { t: 'code', v: 'const a = "**x**";\n  # 제목 아님' }, { t: 'paragraph', lines: [[T('뒤')]] }]);
  // 닫지 않은 코드 블록은 끝까지 코드다.
  assert.deepEqual(parse('```\n열린 채'), [{ t: 'code', v: '열린 채' }]);
  assert.deepEqual(parse('***\n- - -\n___').map(b => b.t), ['hr', 'hr', 'hr']);
});

test('표: 정렬, 모자란 칸은 빈칸, 넘치는 칸은 버린다', () => {
  const [table] = parse('| 독소 | 표적 | 결과 |\n|:--|:-:|--:|\n| 콜레라 | Gs |\n| 백일해 | Gi | cAMP↑ | 넘침 |');
  assert.equal(table.t, 'table');
  assert.deepEqual(table.align, ['left', 'center', 'right']);
  assert.deepEqual(table.head, [[T('독소')], [T('표적')], [T('결과')]]);
  assert.deepEqual(table.rows, [[[T('콜레라')], [T('Gs')], []], [[T('백일해')], [T('Gi')], [T('cAMP↑')]]]);
  // 구분 줄이 없으면 표가 아니다.
  assert.equal(parse('a | b\nc | d')[0].t, 'paragraph');
});

test('깊이 겹친 인용·긴 글에도 멈추지 않는다', () => {
  const deep = parse(`${'> '.repeat(40)}끝`);
  assert.equal(deep[0].t, 'quote');
  const started = Date.now();
  parse(`${'*'.repeat(1000)}${'['.repeat(500)}${'`'.repeat(499)}`);
  parse('**a '.repeat(500));
  assert.ok(Date.now() - started < 2000, '2000자 메모는 금방 끝난다');
});
