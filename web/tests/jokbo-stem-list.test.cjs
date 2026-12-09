// 족보 본문 보기 나누기(web/src/jokbo/stemList.ts, 2026-12-09-jokbo-stem-list).  node --test web/tests/jokbo-stem-list.test.cjs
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
const { splitStemList } = load(path.join(__dirname, '../src/jokbo/stemList.ts'));
const plain = (x) => JSON.parse(JSON.stringify(x));
const marks = (s) => plain(splitStemList(s).items.map(i => i.mark));

test('가. 나. 다. — 물음은 앞에, 보기는 한 줄씩', () => {
  const r = plain(splitStemList('틀린 것으로만 모아진 문항을 고르시오. 가. 공중보건국이 시행하였다. 나. 1932 년-1972 년까지 40 년 동안. 다. 대상자들 대부분이 몰랐다.'));
  assert.equal(r.lead, '틀린 것으로만 모아진 문항을 고르시오.');
  assert.deepEqual(r.items, [
    { mark: '가.', text: '공중보건국이 시행하였다.' },
    { mark: '나.', text: '1932 년-1972 년까지 40 년 동안.' },
    { mark: '다.', text: '대상자들 대부분이 몰랐다.' },
  ]);
});

test('말끝의 「다.」「가.」는 표지가 아니다', () => {
  assert.equal(splitStemList('혈압이 증가. 나트륨이 있다. 옳은 것은?'), null);
  assert.deepEqual(marks('옳은 것은? 가. 수치가 증가한다. 나. 변화가 없다. 다. 감소한다'), ['가.', '나.', '다.']);
});

test('가 하나뿐이면 나누지 않는다', () => {
  assert.equal(splitStemList('다음 중 가. 하나만 있는 글'), null);
});

test('(가) (나) 꼴, ㄱ. ㄴ. 꼴', () => {
  assert.deepEqual(marks('순서가 옳은 것은? (가) umbilical vein (나) Foramen ovale (다) Ductus venosus'), ['(가)', '(나)', '(다)']);
  assert.deepEqual(marks('옳은 것을 모두 고르면? ㄱ. 하나 ㄴ. 둘 ㄷ. 셋'), ['ㄱ.', 'ㄴ.', 'ㄷ.']);
});

test('A 그룹 가·나·다와 B 그룹 a·b·c가 함께', () => {
  assert.deepEqual(marks('틀린 조합은? A 그룹 가. 위조 나. 변조 다. 표절 B 그룹 a. 설문지를 완성 b. 허구의 자료 c. 허위로 기록'),
    ['가.', '나.', '다.', 'a.', 'b.', 'c.']);
});

test('e.g. 같은 로마자는 표지가 아니다', () => {
  assert.equal(splitStemList('e.g. 예를 들면 a.b 처럼'), null);
});

test('줄 끝에서 끊긴 「…연구이 다. 다. 대부분」은 뒤의 다.가 표지', () => {
  const r = plain(splitStemList('틀린 것은? 가. 공중보건국이 시행. 나. 623명 관찰연구이 다. 다. 대부분이 노동자 라. 알고 있었다'));
  assert.deepEqual(r.items.map(i => i.text), ['공중보건국이 시행.', '623명 관찰연구이 다.', '대부분이 노동자', '알고 있었다']);
});

test('로마자 표지 뒤에 바로 한글이 와도 표지', () => {
  assert.deepEqual(marks('고르시오 a. 하나 b. 둘 c.셋'), ['a.', 'b.', 'c.']);
});

test('B 그룹 제목은 앞 보기 끝에서 떼어 둘째 묶음 위에', () => {
  for (const head of ['B 그룹:', '[B그룹]', 'B 그룹']) {
    const r = plain(splitStemList(`틀린 조합은? A 그룹 가. 위조 나. 변조 다. 표절 ${head} a. 완성 b. 첨가`));
    assert.equal(r.items[2].text, '표절');
    assert.equal(r.items[3].head, head);
    assert.equal(r.items[3].text, '완성');
  }
});
