/**
 * 브라우저 탭 제목(2026-12-10 사용자 「왔다갔다하는 과정에서 진짜 아무 탭 이름이나 붙는 거 같아」,
 * docs/changes/2026-12-10-tab-title). 제목은 src/pageTitle.ts 한 곳에서만 쓴다.
 *   node --test web/tests/page-title.test.cjs
 */
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { createRequire } = require('node:module');
const ts = require('../node_modules/typescript');
const webRequire = createRequire(path.resolve(__dirname, '../package.json'));

const src = path.join(__dirname, '../src');

/** pageTitle.ts를 가짜 document와 함께 읽는다. 화면 이름표(MENU_LABEL)는 실제 파일에서 가져온다. */
function load() {
  const document = { title: 'Study_EZ' };
  const labels = fs.readFileSync(path.join(src, 'shell/menuPrefs.ts'), 'utf8').match(/export const MENU_LABEL[^=]*= (\{[\s\S]*?\});/)[1];
  const MENU_LABEL = vm.runInNewContext(`(${labels})`);
  const exports = {};
  const output = ts.transpileModule(fs.readFileSync(path.join(src, 'pageTitle.ts'), 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  }).outputText;
  vm.runInNewContext(output, {
    exports, document,
    require: id => (id === './shell/menuPrefs' ? { MENU_LABEL } : webRequire(id)),
  });
  return { document, ...exports };
}

test('주소로 이름이 정해지는 화면은 좌측 메뉴와 같은 이름을 쓴다', () => {
  const { screenName } = load();
  assert.equal(screenName('/today'), '오늘');
  assert.equal(screenName('/calendar'), '캘린더');
  assert.equal(screenName('/study'), '강의 목록');
  assert.equal(screenName('/wrong-notes'), '오답노트');
  assert.equal(screenName('/notes'), '자유 노트');
  assert.equal(screenName('/notices'), '공지사항');
  assert.equal(screenName('/guide'), '이용방법');
  assert.equal(screenName('/admin'), '관리');
  assert.equal(screenName('/admin/match'), '관리');
  assert.equal(screenName('/bank/s/260101_01/roots'), '복습 퀴즈');
  assert.equal(screenName('/bank/s/260101_01/roots/questions'), '전체 문항');
  // 강의명·모아풀기 종류처럼 화면이 알려 주는 이름은 여기 없다.
  assert.equal(screenName('/lectures/s/260101_01'), null);
  assert.equal(screenName('/study/jokbo-mix'), null);
});

test('이름을 얹지 않는 화면으로 가면 앞 화면의 제목이 남지 않는다', () => {
  const { document, setScreenPath, addTitleLayer } = load();
  // 족보 모아풀기 → 캘린더 (제보 화면 1)
  setScreenPath('/study/jokbo-mix');
  const mix = addTitleLayer();
  mix.set('족보 모아풀기');
  assert.equal(document.title, '족보 모아풀기 · Study_EZ');
  mix.remove();
  setScreenPath('/calendar');
  assert.equal(document.title, '캘린더 · Study_EZ');
  // 캘린더에서 강의를 열어도(주소의 ?event=만 바뀜) 그대로다.
  setScreenPath('/calendar');
  assert.equal(document.title, '캘린더 · Study_EZ');
});

test('받아 온 이름은 오기 전까지 주소의 이름을 보이고, 화면을 떠나면 걷힌다', () => {
  const { document, setScreenPath, addTitleLayer } = load();
  setScreenPath('/lectures/s/260101_01');
  const lecture = addTitleLayer();
  assert.equal(document.title, 'Study_EZ');
  lecture.set('연구윤리 강의');
  assert.equal(document.title, '연구윤리 강의 · Study_EZ');
  lecture.remove();
  setScreenPath('/notes');
  assert.equal(document.title, '자유 노트 · Study_EZ');
});

test('설정 창을 닫으면 아래 화면의 제목으로 돌아간다', () => {
  const { document, setScreenPath, addTitleLayer } = load();
  setScreenPath('/lectures/s/260101_01');
  const lecture = addTitleLayer();
  lecture.set('연구윤리 강의');
  const settings = addTitleLayer();
  settings.set('설정');
  assert.equal(document.title, '설정 · Study_EZ');
  // 설정이 떠 있는 동안 아래 화면의 이름이 바뀌어도 설정이 위다.
  lecture.set('연구윤리 사례학습 1');
  assert.equal(document.title, '설정 · Study_EZ');
  settings.remove();
  assert.equal(document.title, '연구윤리 사례학습 1 · Study_EZ');
});

test('로그인 전에는 사이트 이름만 보인다', () => {
  const { document, setScreenPath } = load();
  setScreenPath('/calendar');
  setScreenPath(null);
  assert.equal(document.title, 'Study_EZ');
});

test('탭 제목은 pageTitle.ts에서만 쓴다', () => {
  const offenders = [];
  (function walk(dir) {
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      const file = path.join(dir, entry.name);
      if (entry.isDirectory()) walk(file);
      else if (/\.tsx?$/.test(entry.name) && file !== path.join(src, 'pageTitle.ts')
        && /document\.title\s*=/.test(fs.readFileSync(file, 'utf8'))) offenders.push(path.relative(src, file));
    }
  })(src);
  assert.deepEqual(offenders, []);
});
