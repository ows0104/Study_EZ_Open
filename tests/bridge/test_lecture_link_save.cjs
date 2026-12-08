// 2026-12-08-study-list-review-link: 확장이 준 개인 대화 링크를 저장하는 자리와,
// 강의 패널을 여는 화면마다 그 저장이 걸려 있는가.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const root = path.resolve(__dirname, '../..');
const ts = require(path.join(root, 'web/node_modules/typescript'));

function loadSave() {
  const calls = [];
  let bumped = 0;
  const dependencies = {
    '../api': { api: async (url, init) => { calls.push({ url, method: init.method, body: JSON.parse(init.body) }); } },
    '../types/lectures': { previewProviders: ['chatgpt', 'gemini', 'claude'] },
    './previewBridge': { bumpPreviewVersion: () => { bumped += 1; } },
  };
  const source = fs.readFileSync(path.join(root, 'web/src/bridge/saveLectureLink.ts'), 'utf8');
  const compiled = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 } }).outputText;
  const exports = {};
  vm.runInNewContext(compiled, { exports, require: id => {
    assert.ok(id in dependencies, `Unexpected dependency ${id}`);
    return dependencies[id];
  } });
  return { save: exports.saveLectureLink, calls, bumped: () => bumped };
}

test('review link is saved to my-review and refreshes the open panel', async () => {
  const { save, calls, bumped } = loadSave();
  await save({ lectureId: '약리학/261208_01', kind: 'chatgpt_review', url: 'https://chatgpt.com/c/review' });
  assert.deepEqual(calls, [{
    url: `/api/lectures/${encodeURIComponent('약리학')}/261208_01/my-review`,
    method: 'PUT',
    body: { provider: 'chatgpt', conversationUrl: 'https://chatgpt.com/c/review' },
  }]);
  assert.equal(bumped(), 1);
});

test('personal preview and shared links keep their own destinations', async () => {
  const { save, calls } = loadSave();
  await save({ lectureId: 'a/1', kind: 'gemini', url: 'https://gemini.google.com/app/x' });
  await save({ lectureId: 'a/1', kind: 'chatgpt_share', url: 'https://chatgpt.com/share/y' });
  assert.deepEqual(calls.map(call => [call.url, call.body]), [
    ['/api/lectures/a/1/my-preview', { provider: 'gemini', conversationUrl: 'https://gemini.google.com/app/x' }],
    ['/api/admin/lectures/a/1/preview', { provider: 'chatgpt', shareUrl: 'https://chatgpt.com/share/y' }],
  ]);
});

test('malformed lecture ids and unknown providers save nothing', async () => {
  const { save, calls, bumped } = loadSave();
  await save({ lectureId: 'no-run', kind: 'chatgpt_review', url: 'u' });
  await save({ lectureId: 'a/1', kind: 'other_review', url: 'u' });
  assert.equal(calls.length, 0);
  assert.equal(bumped(), 0);
});

function sourcesUnder(dir) {
  return fs.readdirSync(dir, { withFileTypes: true }).flatMap(entry => {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) return sourcesUnder(full);
    return /\.(ts|tsx)$/.test(entry.name) ? [full] : [];
  });
}

test('extension links are received in exactly one place, mounted by the app shell', () => {
  // 확장은 링크를 대화를 만든 탭에만 민다. 받는 곳이 화면마다 있으면 빠진 화면(예전 강의 목록)에서 저장이 안 되고,
  // 둘이 동시에 마운트되면 같은 링크를 두 번 저장한다(2026-12-08-one-link-receiver).
  const src = path.join(root, 'web/src');
  const callers = sourcesUnder(src)
    .filter(file => /\b(usePreviewLink|useBankLink)\(/.test(fs.readFileSync(file, 'utf8').replace(/export function \w+\(/g, '')))
    .map(file => path.relative(src, file).split(path.sep).join('/'));
  assert.deepEqual(callers, ['bridge/LinkReceiver.tsx']);
  const receiver = fs.readFileSync(path.join(src, 'bridge/LinkReceiver.tsx'), 'utf8');
  assert.match(receiver, /usePreviewLink\(saveLectureLink\)/);
  assert.match(receiver, /useBankLink\(\)/);
  assert.match(fs.readFileSync(path.join(src, 'App.tsx'), 'utf8'), /<LinkReceiver \/>/);
});
