// 풀이 화면 단축키의 행동 표와 키 판정(web/src/shortcuts/catalog.ts).  node --test web/tests/shortcuts.test.cjs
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
const sc = load(path.join(__dirname, '../src/shortcuts/catalog.ts'));
// vm 안에서 만든 값은 프로토타입이 달라 deepStrictEqual이 같다고 보지 않는다.
const plain = (x) => JSON.parse(JSON.stringify(x));
const defaults = () => sc.resolveBindings({});

test('기본 키는 같은 상황·같은 Phase에서 겹치지 않는다', () => {
  const b = defaults();
  for (const context of ['preview', 'review', 'jokbo']) {
    for (const phase of ['front', 'back']) {
      const seen = new Map();
      for (const a of sc.actionsOf(context).filter(a => a.phases.includes(phase))) {
        assert.deepEqual(plain(b[a.id]), plain(a.keys), `${a.id}의 기본 키가 그대로 듣는다`);
        for (const key of b[a.id]) {
          assert.equal(seen.get(key), undefined, `${context}/${phase}: ${key}가 ${seen.get(key)}와 ${a.id}에 겹침`);
          seen.set(key, a.id);
        }
      }
    }
  }
});

test('족보 답 화면: 담기 1 · 빼기 2', () => {
  const b = defaults();
  assert.equal(sc.matchAction(b, 'jokbo', 'back', '1'), 'jokbo.keep');
  assert.equal(sc.matchAction(b, 'jokbo', 'back', '2'), 'jokbo.drop');
  assert.equal(sc.matchAction(b, 'jokbo', 'front', '1'), 'jokbo.pick1');
});

test('행동 ID는 겹치지 않고 서버가 받는 모양이다', () => {
  const ids = sc.ACTIONS.map(a => a.id);
  assert.equal(new Set(ids).size, ids.length);
  for (const a of sc.ACTIONS) {
    assert.match(a.id, /^[A-Za-z][A-Za-z0-9]*(\.[A-Za-z0-9]+){1,3}$/);
    assert.ok(a.id.startsWith(a.context + '.'));
    assert.ok(sc.KIND_LABEL[a.context][a.kind], `${a.id}의 유형 ${a.kind}에 이름이 있다`);
    for (const key of a.keys) assert.ok(sc.isBindable(key), `${a.id}의 ${key}`);
  }
});

test('키 이름은 자판 자리로 읽는다', () => {
  const t = sc.keyToken;
  assert.equal(t({ key: 'z', code: 'KeyZ' }), 'Z');
  assert.equal(t({ key: 'ㅋ', code: 'KeyZ' }), 'Z', '한글 입력 상태');
  assert.equal(t({ key: 'Z', code: 'KeyZ', shiftKey: true }), 'Shift+Z');
  assert.equal(t({ key: 'z', code: 'KeyZ', ctrlKey: true }), 'Ctrl+Z');
  assert.equal(t({ key: 'z', code: 'KeyZ', metaKey: true }), 'Meta+Z');
  assert.equal(t({ key: '1', code: 'Digit1' }), '1');
  assert.equal(t({ key: '!', code: 'Digit1', shiftKey: true }), 'Shift+1');
  assert.equal(t({ key: '1', code: 'Numpad1' }), '1', '숫자 패드');
  assert.equal(t({ key: 'End', code: 'Numpad1' }), 'End', 'Num Lock이 꺼진 숫자 패드');
  assert.equal(t({ key: ' ', code: 'Space' }), 'Space');
  assert.equal(t({ key: 'Enter', code: 'NumpadEnter' }), 'Enter');
  assert.equal(t({ key: 'Delete', code: 'Delete' }), 'Delete');
  assert.equal(t({ key: '~', code: 'Backquote', shiftKey: true }), 'Shift+`');
  assert.equal(t({ key: 'ArrowLeft', code: 'ArrowLeft' }), 'ArrowLeft');
  // 검사 도구가 code 없이(또는 엉뚱한 code로) 보내는 키
  assert.equal(t({ key: 'z' }), 'Z');
  assert.equal(t({ key: 'Delete', code: 'DigitDelete' }), 'Delete');
  assert.equal(t({ key: ' ' }), 'Space');
  // 조합 키만, 자리를 모르는 글자
  assert.equal(t({ key: 'Shift', code: 'ShiftLeft', shiftKey: true }), null);
  assert.equal(t({ key: 'Process', code: '' }), null);
  assert.equal(t({ key: 'ㅂ' }), null);
});

test('키 이름 표시와 aria 값', () => {
  assert.equal(sc.keyLabel('Meta+Z'), '⌘+Z');
  assert.equal(sc.keyLabel('Delete'), 'Del');
  assert.equal(sc.keyLabel('ArrowRight'), '→');
  assert.equal(sc.keyLabel('Ctrl++'), 'Ctrl++');
  assert.equal(sc.ariaKeys(['Z', 'Ctrl+Z', 'Meta+Z']), 'Z Control+Z Meta+Z');
  assert.equal(sc.ariaKeys([]), undefined);
  assert.equal(sc.isBindable('Escape'), false);
  assert.equal(sc.isBindable('Hyper+Z'), false);
  assert.equal(sc.isBindable('Ctrl+Ctrl+Z'), false);
  assert.equal(sc.isBindable('F5'), true);
});

test('같은 Phase의 다른 행동이 쓰는 키는 받지 않는다', () => {
  // 앞면의 답 보기에 V(앞면의 선지 보기·접기)
  let r = sc.addKey({}, 'review.reveal', 'V');
  assert.equal(r.ok, false);
  assert.match(r.reason, /앞면의 「선지 보기·접기」/);
  // 뒷면의 Again에 Z(앞·뒤 공통 되돌리기)
  r = sc.addKey({}, 'review.again', 'Z');
  assert.equal(r.ok, false);
  assert.match(r.reason, /뒷면의 「되돌리기」/);
  // 앞·뒤 공통 행동에는 어느 한 면에서 쓰는 키도 못 준다
  r = sc.addKey({}, 'review.undo', '1');
  assert.equal(r.ok, false);
  // 유형이 달라도 같은 Phase면 막는다(힌트 H ↔ 선지 V는 한 문항에 같이 나온다)
  assert.equal(sc.addKey({}, 'review.clue', 'V').ok, false);
  // 이미 가진 키, Esc
  assert.equal(sc.addKey({}, 'review.reveal', 'Space').ok, false);
  assert.equal(sc.addKey({}, 'review.reveal', 'Escape').ok, false);
});

test('다른 Phase·다른 상황과는 같은 키를 쓸 수 있다', () => {
  // 앞면의 답 보기에 뒷면 평가 키가 아닌 새 키
  let r = sc.addKey({}, 'review.reveal', 'F');
  assert.equal(r.ok, true);
  assert.deepEqual(plain(r.overrides), { 'review.reveal': ['Space', 'Enter', 'F'] });
  // 뒷면 Good에 Space(앞면 답 보기의 키) — Phase가 다르다
  r = sc.addKey({}, 'review.good', 'Space');
  assert.equal(r.ok, true);
  const b = sc.resolveBindings(r.overrides);
  assert.equal(sc.matchAction(b, 'review', 'front', 'Space'), 'review.reveal');
  assert.equal(sc.matchAction(b, 'review', 'back', 'Space'), 'review.good');
  // 복습에서 쓰는 V를 족보 별표에 — 상황이 다르다
  assert.equal(sc.addKey({}, 'jokbo.star', 'V').ok, true);
});

test('키를 옮기려면 먼저 빼고 준다', () => {
  let o = sc.removeKey({}, 'review.exclude', 'Delete');
  assert.deepEqual(plain(o), { 'review.exclude': [] });
  assert.equal(sc.matchAction(sc.resolveBindings(o), 'review', 'front', 'Delete'), null);
  const r = sc.addKey(o, 'review.skip', 'Delete');
  assert.equal(r.ok, true);
  o = r.overrides;
  const b = sc.resolveBindings(o);
  assert.equal(sc.matchAction(b, 'review', 'back', 'Delete'), 'review.skip');
  // 제외하기를 기본값으로 돌려도 남이 가져간 Delete는 돌아오지 않는다(겹치지 않는다)
  const back = sc.resolveBindings(sc.resetKeys(o, { id: 'review.exclude' }));
  assert.deepEqual(plain(back['review.exclude']), []);
  assert.deepEqual(plain(back['review.skip']), ['Delete']);
});

test('기본값과 같아지면 설정에서 빠진다', () => {
  let o = sc.addKey({}, 'preview.reveal', 'F').overrides;
  o = sc.removeKey(o, 'preview.reveal', 'F');
  assert.deepEqual(plain(o), {});
  o = sc.addKey({ 'jokbo.star': ['W'] }, 'preview.reveal', 'F').overrides;
  assert.deepEqual(plain(sc.resetKeys(o, { context: 'preview' })), { 'jokbo.star': ['W'] });
  assert.deepEqual(plain(sc.resetKeys(o, { id: 'jokbo.star' })), { 'preview.reveal': ['Space', 'Enter', 'F'] });
});

test('저장된 값이 이상해도 겹치는 키 없이 읽는다', () => {
  const b = sc.resolveBindings({
    'review.again': ['1', '1', 'Z', 'Escape', 42, 'Hyper+Q'],   // 중복·되돌리기와 겹침·Esc·모양 틀림
    'review.undo': ['Z'], 'review.nope': ['X'], 'review.hard': 'oops',
  });
  assert.deepEqual(plain(b['review.again']), ['1', 'Z'], '바꾼 행동끼리는 표의 앞쪽이 먼저 갖는다');
  assert.deepEqual(plain(b['review.undo']), [], '뒤쪽은 겹치는 키를 잃는다');
  assert.deepEqual(plain(b['review.hard']), ['2'], '목록이 아니면 기본값');
  assert.equal(b['review.nope'], undefined);
  // 사용자가 가져간 키는 안 바꾼 행동의 기본 키보다 먼저다
  const c = sc.resolveBindings({ 'review.skip': ['H'] });
  assert.deepEqual(plain(c['review.skip']), ['H']);
  assert.deepEqual(plain(c['review.clue']), []);
});

test('키는 행동 하나에 8개까지', () => {
  let o = {};
  for (const key of ['A', 'B', 'C', 'D', 'E', 'F']) o = sc.addKey(o, 'preview.reveal', key).overrides;
  assert.equal(sc.resolveBindings(o)['preview.reveal'].length, 8);
  assert.equal(sc.addKey(o, 'preview.reveal', 'G').ok, false);
});

test('지금 화면의 행동: 이 Phase의 공통과 지금 유형', () => {
  const now = (phase, kinds) => sc.actionsOf('review').filter(a => sc.isCurrent(a, phase, kinds)).map(a => a.id);
  const front = now('front', ['recall', 'clue']);
  assert.ok(front.includes('review.reveal') && front.includes('review.choices') && front.includes('review.clue') && front.includes('review.undo'));
  assert.ok(!front.includes('review.pick1') && !front.includes('review.again') && !front.includes('review.photoNext'));
  const back = now('back', []);
  assert.ok(back.includes('review.easy') && back.includes('review.exclude') && !back.includes('review.reveal'));
});

test('설정에서 키를 누르면 더하지 않고 그 키를 바꾼다', () => {
  let r = sc.setKey({}, 'review.reveal', 'Enter', 'F');
  assert.equal(r.ok, true);
  assert.deepEqual(plain(r.overrides), { 'review.reveal': ['Space', 'F'] });
  // 키가 없는 행동에는 처음 준다
  const empty = sc.ACTIONS.find(a => a.context === 'review' && a.keys.length === 0);
  r = sc.setKey({}, empty.id, null, 'F8');
  assert.equal(r.ok, true);
  assert.deepEqual(plain(r.overrides[empty.id]), ['F8']);
  // 같은 키로 바꾸면 그대로, 이 행동의 다른 키면 거절
  assert.equal(sc.setKey({}, 'review.reveal', 'Enter', 'Enter').ok, true);
  assert.equal(sc.setKey({}, 'review.reveal', 'Enter', 'Space').ok, false);
});

test('다른 행동의 키는 묻고, 바꾸기면 그 행동에서 빼고 준다', () => {
  let r = sc.setKey({}, 'review.reveal', 'Enter', 'V');
  assert.equal(r.ok, false);
  assert.equal(r.conflict.action.label, '선지 보기·접기');
  r = sc.setKey({}, 'review.reveal', 'Enter', 'V', true);
  assert.equal(r.ok, true);
  const b = sc.resolveBindings(r.overrides);
  assert.deepEqual(plain(b['review.reveal']), ['Space', 'V']);
  assert.ok(!b[sc.ACTIONS.find(a => a.label === '선지 보기·접기' && a.context === 'review').id].includes('V'));
  // 어느 면에서도 두 행동이 한 키를 쓰지 않는다
  for (const phase of ['front', 'back']) {
    const owners = sc.ACTIONS.filter(a => a.context === 'review' && a.phases.includes(phase) && (b[a.id] ?? []).includes('V'));
    assert.ok(owners.length <= 1);
  }
});

test('별표 기본 키는 `(2026-12-08), 한글 입력 중에도 같은 자리', () => {
  const b = sc.resolveBindings({});
  for (const context of ['review', 'jokbo']) {
    assert.deepEqual(plain(b[`${context}.star`]), ['`', 'Shift+`']);
    for (const phase of ['front', 'back']) {
      assert.equal(sc.matchAction(b, context, phase, sc.keyToken({ code: 'Backquote', key: '`' })), `${context}.star`);
      assert.equal(sc.matchAction(b, context, phase, sc.keyToken({ code: 'Backquote', key: 'Process' })), `${context}.star`);
      assert.equal(sc.matchAction(b, context, phase, sc.keyToken({ code: 'Backquote', key: '~', shiftKey: true })), `${context}.star`);
      assert.notEqual(sc.matchAction(b, context, phase, sc.keyToken({ code: 'KeyQ', key: 'q' })), `${context}.star`);
    }
  }
});
