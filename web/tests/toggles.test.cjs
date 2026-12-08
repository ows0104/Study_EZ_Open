/**
 * 스위치는 공용 `<Toggle>` 하나로만 만든다(2026-12-08 사용자 「모든 스위치는 전부 토글로… 앞으로 만드는 스위치에도」,
 * docs/changes/2026-12-08-account-switches). 화면 코드가 role="switch"를 직접 그리거나 스위치 값을 localStorage에
 * 따로 저장하면 여기서 막힌다 — 값은 `src/preferences.ts`(계정별 서버 저장)로 받는다.
 */
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const SRC = path.join(__dirname, '..', 'src');
// 운영 화면이 아닌 것: 가짜 데이터 프로토타입.
const SKIP = new Set(['redesign-prototype', 'connection-pilot']);
function files(dir) {
  return fs.readdirSync(dir, { withFileTypes: true }).flatMap(entry => {
    if (entry.isDirectory()) return SKIP.has(entry.name) ? [] : files(path.join(dir, entry.name));
    return /\.tsx?$/.test(entry.name) ? [path.join(dir, entry.name)] : [];
  });
}
const rel = file => path.relative(SRC, file).split(path.sep).join('/');

test('role="switch"는 Toggle.tsx에서만 그린다', () => {
  const found = files(SRC).filter(file => /role=["']switch["']/.test(fs.readFileSync(file, 'utf8'))).map(rel);
  assert.deepEqual(found, ['Toggle.tsx']);
});

test('Toggle을 쓰는 화면은 스위치 값을 localStorage에 직접 쓰지 않는다', () => {
  // 풀이 중 답안·이어풀기처럼 스위치가 아닌 것을 localStorage에 두는 화면. 스위치 값은 여기에도 두지 않는다.
  const drafts = new Set(['bank/RootSolve.tsx', 'jokbo/JokboPage.tsx', 'preferences.ts']);
  const found = files(SRC).filter(file => {
    const text = fs.readFileSync(file, 'utf8');
    return /<Toggle\b/.test(text) && /localStorage\.setItem/.test(text) && !drafts.has(rel(file));
  }).map(rel);
  assert.deepEqual(found, []);
});
