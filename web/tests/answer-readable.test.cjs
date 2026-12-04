const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const ts = require('typescript');
const React = require('react');
const { renderToStaticMarkup } = require('react-dom/server');

function load(file) {
  const code = ts.transpileModule(fs.readFileSync(file, 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022, jsx: ts.JsxEmit.ReactJSX },
  }).outputText;
  const context = vm.createContext({ exports: {}, require: name => {
    if (name.endsWith('/SlideImage')) return { SlideImage: () => null };
    if (name.endsWith('/BankSlides')) return { BankSlides: () => null };
    if (name.endsWith('/BankSourceNote')) return { BankSourceNote: () => null };
    if (name.endsWith('.css')) return {};
    if (name.startsWith('.')) {
      const target = path.resolve(path.dirname(file), name);
      return load(fs.existsSync(target + '.tsx') ? target + '.tsx' : target + '.ts');
    }
    return require(name);
  }});
  vm.runInContext(code, context);
  return context.exports;
}
const { AnswerPoints } = load(path.join(__dirname, '../src/bank/AnswerPoints.tsx'));
const { AnswerBody } = load(path.join(__dirname, '../src/bank/BankQuestion.tsx'));
const first = 'C. difficile와 e.g. 같은 약어와 0.5 mg/kg 같은 수치는 문장 중간에서 나누지 않고 원래 표기 그대로 보존한다.';
const second = '설명은 각 문장이 전하는 의미와 조건을 유지한 채 다음 줄로 이어지며, 후속 문장의 첫 줄에 들여쓰기를 적용한다.';
const third = '정답을 채점하는 핵심 표현은 문장이 나뉘어도 같은 위치에 강조하여 표시한다.';
const text = `${first} ${second} ${third}`;
const plain = html => html.replace(/<[^>]+>/g, '');
const render = props => renderToStaticMarkup(React.createElement(AnswerPoints, { readable: true, ...props }));
const question = { format: 'list', question_id: 'fixture', question: '', options: [], matching_left: [], matching_right: [] };
const answer = { answer: text, answerUnits: [], answerPairs: [], correctOrder: [], correctOptionIds: [], medicalReview: null, slides: [] };
const body = (q, a) => renderToStaticMarkup(React.createElement(AnswerBody, {
  question: { ...question, ...q }, answer: { ...answer, ...a },
}));

test('list siblings align from the first row and nested bullets keep their indentation', () => {
  const text = '1. **첫 항목**\n   - 하위 항목\n2. 다음 항목\n\t• 다른 하위 항목';
  const html = render({ text, units: ['첫 항목'] });
  assert.equal((html.match(/class="bank-readable-line is-list"/g) || []).length, 4);
  assert.ok(!html.includes('is-indented'));
  assert.ok(html.includes('margin-inline-start:1.5em'));
  assert.ok(html.includes('margin-inline-start:2em'));
  assert.equal(plain(html), text.replace(/\*\*/g, ''));
  assert.ok(html.includes('class="bank-answer-point">첫 항목</strong>'));
});

test('list format aligns unmarked and colon-labeled answer rows including the first row', () => {
  for (const text of ['첫 항목\n둘째 항목\n셋째 항목', '**분류 A**: 첫 항목\n분류 B: 둘째 항목\n  하위 설명']) {
    const html = body({ format: 'list' }, { answer: text });
    assert.ok(!html.includes('is-indented'));
    assert.equal(plain(html).replace(/\s/g, '').includes(text.replace(/\*\*/g, '').replace(/\s/g, '')), true);
  }
});

test('list format aligns unmarked question rows including the first row', () => {
  const { QuestionBody } = load(path.join(__dirname, '../src/bank/BankQuestion.tsx'));
  const html = renderToStaticMarkup(React.createElement(QuestionBody, {
    question: { ...question, question: '분류 A: 첫 조건\n분류 B: 둘째 조건\n  하위 조건' },
    answer: null, picked: new Set(), onPick: () => {},
  }));
  assert.ok(!html.includes('is-sentence') && !html.includes('is-item'));
  assert.ok(html.includes('margin-inline-start:1em'));
});

test('explicit list rows keep long sentences within their own item', () => {
  const html = render({ text: `1. ${first} ${second}\n2. ${third}` });
  assert.equal((html.match(/class="bank-readable-line is-list"/g) || []).length, 2);
});

test('list question stems retain sibling and nested row layout with cloze answers', () => {
  const { BankStem } = load(path.join(__dirname, '../src/bank/BankStem.tsx'));
  const html = renderToStaticMarkup(React.createElement(BankStem, {
    text: '1. {{c1}}\n  - {{c2}}\n2. **항목**', cloze: true, answerUnits: ['답 하나', '답 둘'],
  }));
  assert.equal((html.match(/class="bank-stem-line is-list"/g) || []).length, 3);
  assert.ok(html.includes('margin-inline-start:1em'));
  assert.ok(!html.includes('is-sentence'));
  assert.ok(html.indexOf('답 하나') < html.indexOf('답 둘'));
});

test('long answers use sentence rows without changing the text or splitting abbreviations and decimals', () => {
  const html = render({ text });
  assert.equal((html.match(/class="bank-readable-line/g) || []).length, 3);
  assert.equal((html.match(/class="bank-readable-line is-indented"/g) || []).length, 2);
  assert.equal(plain(html), text);
  assert.ok(html.includes(first));
});

test('cross-sentence scoring and bold retain emphasis on both sides of each line break', () => {
  const bold = render({ text: `**${text}**` });
  assert.equal((bold.match(/<strong>/g) || []).length, 3);
  assert.equal(plain(bold), text);
  const scored = render({ text, units: [text] });
  assert.equal((scored.match(/class="bank-answer-point"/g) || []).length, 3);
  assert.equal(plain(scored), text);
  const keyword = render({ text, units: ['0.5 mg/kg', '핵심 표현'] });
  assert.ok(keyword.includes('class="bank-answer-point">0.5 mg/kg</strong>'));
  assert.ok(keyword.includes('class="bank-answer-point">핵심 표현</strong>'));
});

test('short answers keep their compact markup and explicit multiline text stays readable', () => {
  assert.equal(render({ text: '**짧은 정답**' }), '<strong>짧은 정답</strong>');
  assert.equal(render({ text: '한 문장이다. 짧은 설명이다.' }), '한 문장이다. 짧은 설명이다.');
  const multiline = '첫 줄이다.\r\n  **둘째 줄**이다.\n셋째 줄이다.';
  const html = render({ text: multiline });
  assert.equal((html.match(/class="bank-readable-line/g) || []).length, 3);
  assert.equal(plain(html), multiline.replace(/\*\*/g, ''));
  assert.ok(html.includes('<strong>둘째 줄</strong>'));
  assert.ok(!render({ text, readable: false }).includes('bank-readable'));
});

test('main answers, general explanations, short-answer context, and scoring items use sentence rows', () => {
  const main = body({}, { explanation: text });
  assert.equal((main.match(/class="bank-readable"/g) || []).length, 2);
  const basic = body({ format: 'basic' }, { answerUnits: ['핵심 표현'] });
  assert.ok(basic.includes('<summary>설명 보기</summary><p><span class="bank-readable">'));
  const unit = body({ format: 'basic' }, { answerUnits: [text] });
  assert.ok(unit.includes('<li><span class="bank-readable">'));
  assert.equal((unit.match(/class="bank-answer-point"/g) || []).length, 3);
});

test('legacy O/X and per-option explanations also use sentence rows', () => {
  const ox = body({ format: 'ox' }, { answer: 'X', answerUnits: [text] });
  assert.ok(ox.includes('bank-ox-answer') && !ox.includes('bank-ox-explanation'));
  assert.equal((ox.match(/class="bank-readable"/g) || []).length, 1);
  const choice = body({ format: 'mcq', options: [{ id: 'A', text: '보기 A' }] }, {
    answer: 'A', answerUnits: [`A: ${text}`], correctOptionIds: ['A'],
  });
  assert.ok(choice.includes('bank-choice-explanation'));
  assert.equal((choice.match(/class="bank-readable"/g) || []).length, 1);
  assert.equal((choice.match(/class="bank-readable-line/g) || []).length, 3);
});


test('OX explanations color only authored key phrases blue, including legacy reasons', () => {
  const a = { answer: 'X', answerUnits: ['X'], explanation: '판단은 **구별 키워드**로 한다.' };
  const html = body({ format: 'ox' }, a);
  assert.ok(html.includes('판단은 <strong class="bank-answer-point">구별 키워드</strong>로 한다.'));
  const legacy = body({ format: 'ox' }, { answer: 'X', answerUnits: ['X', '근거는 **키워드**다.'] });
  assert.ok(legacy.includes('근거는 <strong class="bank-answer-point">키워드</strong>다.'));
});

// 2026-11-16 사용자: OX는 이유가 답이다 — 정답 칸에 「X: 이유」, 해설 칸은 따로 없다.
test('OX shows the reason on the answer line as "X: reason", not in a separate explanation', () => {
  const plainText = html => html.replace(/<[^>]+>/g, '');
  const html = body({ format: 'ox' }, { answer: 'X', answerUnits: ['X'], explanation: 'O1은 협막을 만들지 않는다.' });
  assert.ok(html.includes('<p class="quiz-answer bank-ox-answer">'));
  assert.ok(plainText(html).includes('X: O1은 협막을 만들지 않는다.'));
  assert.ok(!html.includes('<h2>해설</h2>'));
  const yes = body({ format: 'ox' }, { answer: 'o', answerUnits: ['O'], explanation: '맞다.' });
  assert.ok(plainText(yes).includes('O: 맞다.'));
  // 이유가 없으면 예전처럼 O/X만 두고 해설 없음을 알린다.
  const bare = body({ format: 'ox' }, { answer: 'X', answerUnits: ['X'] });
  assert.ok(!bare.includes('bank-ox-answer') && bare.includes('이 문항에 등록된 해설이 없습니다.'));
  // 내가 고친 답은 쓴 글 그대로.
  const mine = body({ format: 'ox' }, { answer: 'X 내 설명', answerUnits: ['X'], explanation: '원래 이유', personalAnswer: true });
  assert.ok(!mine.includes('bank-ox-answer') && !plainText(mine).includes('원래 이유') && plainText(mine).includes('X 내 설명'));
});

// 2026-12-02 사용자: 「정답을 수정하면 파란색이 안돼. 강조표시도 안되는듯」 — 서버는 고친 답의 채점 단위를 비운다.
test('a personally edited answer stays blue, and **marks** color only the marked part', () => {
  const mine = body({ format: 'basic', personalEdited: true }, { answer: '내가 고친 답', answerUnits: [], personalAnswer: true });
  assert.ok(mine.includes('<p class="quiz-answer bank-answer-point">내가 고친 답</p>'));
  const marked = body({ format: 'basic', personalEdited: true }, { answer: '앞 **핵심** 뒤', answerUnits: [], personalAnswer: true });
  assert.ok(marked.includes('<p class="quiz-answer">앞 <strong class="bank-answer-point">핵심</strong> 뒤</p>'));
  // 공용 답은 그대로: 단위가 없다고 전체를 칠하지 않는다.
  const shared = body({ format: 'list' }, { answer: '가; 나', answerUnits: [] });
  assert.ok(!shared.includes('quiz-answer bank-answer-point'));
});

const { clozeDraft, clozeAnswer, editorQuestion, saveQuestion } = load(path.join(__dirname, '../src/bank/authoring.ts'));
test('cloze edits derive ordered repeated answers and transport only hidden markers', () => {
  assert.equal(clozeDraft('앞 {{c1}} 뒤 {{c2}} 반복 {{c1}}', ['A', '**B**', 'A']), '앞 {A} 뒤 {**B**} 반복 {A}');
  const saved = clozeAnswer('앞 {A} 뒤 {**B**} 반복 {A}');
  assert.equal(saved.question, '앞 {{c1}} 뒤 {{c1}} 반복 {{c1}}');
  assert.deepEqual(Array.from(saved.answer_units), ['A', '**B**', 'A']);
  assert.equal(saved.answer, '앞 A 뒤 **B** 반복 A');
  assert.equal(clozeAnswer('값 { }').answer_units[0], '');
});
test('one answer edit synchronizes basic, list and OX while preserving legacy explanations', () => {
  for (const format of ['basic', 'list', 'ox']) {
    const answer = format === 'list' ? 'A\nB' : format === 'ox' ? 'O' : '새 답';
    const saved = saveQuestion({ format, answer, answer_units: ['옛 답'] });
    assert.equal(saved.answer_units.join('|'), format === 'list' ? 'A|B' : answer);
  }
  const legacy = editorQuestion({ format: 'ox', question: '발문', answer: 'X', answer_units: ['X', '판단 근거'] });
  assert.equal(legacy.explanation, '판단 근거');
});

test('긴 나열의 「대표 + 갈래」 답은 대표만 굵게, 갈래 줄은 단위 강조 없이 보인다 (2026-11-25)', () => {
  const units = ['고열', '오한', '인후통', '기침', '임파선염', '림프절 비대'];
  const layered = '**대표: 인후통, 고열**\n갈래:\n인후·기도 — 인후통, 기침\n전신 — 고열, 오한\n림프절 — 임파선염, 림프절 비대';
  const html = body({}, { answer: layered, answerUnits: units });
  assert.match(html, /<strong>대표: 인후통, 고열<\/strong>/);
  assert.doesNotMatch(html, /bank-answer-point/);
  assert.equal((html.match(/bank-readable-line/g) || []).length, 5);
  assert.doesNotMatch(html, /bank-units/);   // 모든 단위가 답 글에 있어 아래 남은 단위 목록이 없다
  const flat = body({}, { answer: units.join('; '), answerUnits: units });
  assert.match(flat, /bank-answer-point/);   // 대표 줄이 없는 나열은 지금처럼
});
