/**
 * 자유 노트 플로팅 버튼은 설정 「일반」의 스위치를 켠 계정에만 뜬다. 기본은 꺼짐
 * (2026-12-09 사용자 「설정에서 끄고켜고… 기본 설정은 끈거」, docs/changes/2026-12-09-note-float-toggle).
 *   node --test web/tests/note-float.test.cjs
 */
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const read = rel => fs.readFileSync(path.join(__dirname, '..', 'src', rel), 'utf8');

test('플로팅 버튼은 계정 스위치를 읽고, 꺼져 있으면 그리지 않는다', () => {
  const src = read('notes/FloatingNotes.tsx');
  assert.match(src, /useFlagPreference\(NOTE_FLOAT_KEY, false\)/);
  assert.match(src, /if \(!enabled \|\| pathname === '\/notes'\) return null;/);
});

test('설정 일반 탭에 같은 키의 스위치가 있고 기본·초기화 값은 꺼짐', () => {
  const src = read('settings/SettingsPage.tsx');
  assert.match(src, /useFlagPreference\(NOTE_FLOAT_KEY, false\)/);
  assert.match(src, /<Row label="자유 노트 플로팅">\s*<Toggle checked=\{noteFloat\} onChange=\{setNoteFloat\}/);
  assert.match(src, /setNoteFloat\(false\);/);
});
