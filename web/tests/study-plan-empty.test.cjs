// 「오늘 복습」: 시험 범위에 열린 Main-Quiz가 없으면 목표를 숨긴다(2026-11-29).
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const ts = require('../node_modules/typescript');

const source = fs.readFileSync(path.join(__dirname, '../src/types/studyPlan.ts'), 'utf8');
const mod = {};
vm.runInNewContext(ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
}).outputText, { exports: mod });
const { hasNoQuestions } = mod;

test('no lecture in the exam range has an open Main-Quiz', () => {
  assert.equal(hasNoQuestions({ lectureCount: 19, unassessedLectures: 19 }), true);
});

test('one open Main-Quiz is enough to show the goal', () => {
  assert.equal(hasNoQuestions({ lectureCount: 19, unassessedLectures: 18 }), false);
});

test('an empty plan is not treated as missing questions', () => {
  assert.equal(hasNoQuestions({ lectureCount: 0, unassessedLectures: 0 }), false);
});
