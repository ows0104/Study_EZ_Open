// 블럭 예습 일괄(2026-12-06): 자동전송 탭을 뒤에서 열고, 가려진 탭도 공유 링크를 만든다.
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const bridge = path.join(__dirname, '../../bridge');
const read = name => fs.readFileSync(path.join(bridge, name), 'utf8');

function background(local = {}) {
  const created = [];
  let receive;
  const context = vm.createContext({ URL, console, importScripts() {}, chrome: {
    runtime: { onMessage: { addListener(fn) { receive = fn; } }, onConnect: { addListener() {} } },
    storage: {
      session: { async get() { return {}; }, async set() {}, async remove() {} },
      local: { async get(key) { return key in local ? { [key]: local[key] } : {}; } },
    },
    tabs: { onUpdated: { addListener() {} }, onRemoved: { addListener() {} }, onActivated: { addListener() {} },
      async create(input) { created.push(input); return { id: 50 + created.length }; },
      async sendMessage() {} },
  } });
  vm.runInContext(read('protocol.js'), context);
  vm.runInContext(read('background.js'), context);
  const open = payload => new Promise(resolve => {
    receive({ type: 'STUDYEZ_OPEN_PREVIEW', payload: {
      requestId: 'r', lectureId: 'subject/run', provider: 'chatgpt', prompt: 'p',
      files: [{ filename: 'a.pdf', downloadUrl: 'https://d0ec59549fea0c13f1b7fe9f724df93b.r2.cloudflarestorage.com/a.pdf' }],
      ...payload,
    } }, { tab: { id: 7, url: 'https://studyez.kr/calendar' } }, resolve);
  });
  return { context, open, created };
}

const SHARED_AUTO = 'studyez-consent:auto-v1:chatgpt:shared';

test('a background auto-send opens behind only once this Chrome has consented to that auto-send', async () => {
  const consented = background({ [SHARED_AUTO]: true });
  assert.equal((await consented.open({ mode: 'shared', autoSend: true, background: true })).ok, true);
  assert.equal(consented.created[0].active, false);

  // 동의가 없으면 확인 카드를 눌러야 하므로 앞에 띄운다.
  const fresh = background();
  assert.equal((await fresh.open({ mode: 'shared', autoSend: true, background: true })).ok, true);
  assert.equal(fresh.created[0].active, true);

  // 수동 입력 동의나 다른 모드의 동의로는 뒤에서 열지 않는다.
  const manualOnly = background({ 'studyez-consent:manual-v1:chatgpt:shared': true, 'studyez-consent:auto-v1:chatgpt:personal': true });
  await manualOnly.open({ mode: 'shared', autoSend: true, background: true });
  assert.equal(manualOnly.created[0].active, true);
});

test('without the background flag, or without auto-send, the tab opens in front as before', async () => {
  const b = background({ [SHARED_AUTO]: true, 'studyez-consent:manual-v1:chatgpt:shared': true });
  await b.open({ mode: 'shared', autoSend: true });
  await b.open({ mode: 'shared', autoSend: false, background: true });
  assert.deepEqual(b.created.map(input => input.active), [true, true]);
});

test('the consent key background reads is the one chatgpt-bridge writes', () => {
  const source = read('chatgpt-bridge.js');
  const pick = pattern => { const match = pattern.exec(source); assert.ok(match, String(pattern)); return match[0]; };
  const bridgeContext = vm.createContext({});
  vm.runInContext([
    pick(/const CONSENT_KEY = [^\n]+/), pick(/const AUTO_CONSENT_VERSION = [^\n]+/),
    pick(/function consentScopeFor\(payload\) \{[\s\S]*?\n\}/),
  ].join('\n'), bridgeContext);
  const { context } = background();
  for (const mode of ['shared', 'personal', 'review', 'bank']) {
    const payload = { provider: 'chatgpt', mode, autoSend: true };
    bridgeContext.payload = payload;
    context.payload = payload;
    assert.equal(
      vm.runInContext('`studyez-consent:${autoSendConsentScope(payload)}`', context),
      vm.runInContext('CONSENT_KEY + consentScopeFor(payload)', bridgeContext),
    );
  }
});

function share(hidden) {
  const state = { poll: null, observer: null, clicked: 0 };
  const context = vm.createContext({
    chrome: { runtime: { id: 'extension-id', onMessage: { addListener() {} }, sendMessage(_m, callback) { callback?.({ ok: true }); } } },
    document: {
      hidden, body: { innerText: '' },
      querySelector: () => { state.clicked++; return null; }, querySelectorAll: () => [],
    },
    location: { pathname: '/c/our-conversation' },
    URL, console: { info() {}, warn() {}, error() {} }, Date, setTimeout: callback => callback(),
    window: { setInterval: callback => { state.poll = callback; return 1; }, clearInterval() {} },
    MutationObserver: class { constructor(callback) { state.observer = callback; } observe() {} disconnect() {} },
  });
  const source = read('chatgpt-share.js');
  vm.runInContext(read('bank-file.js'), context);
  vm.runInContext(source.slice(0, source.lastIndexOf('void initialize()')), context);
  return { context, state };
}

test('a hidden ChatGPT tab still checks for a finished turn instead of waiting to be looked at', async () => {
  const s = share(true);
  let calls = 0;
  s.context.publish = async () => { calls++; return 'published'; };
  s.context.watchForCompletedTurns();
  await s.state.poll();
  assert.equal(calls, 1);
});

test('a hidden tab never opens the share dialog; it fails so the outer retry tries again later', async () => {
  const s = share(true);
  await assert.rejects(s.context.publishViaDialog('our-conversation', ''), /가려져/);
  assert.equal(s.state.clicked, 0);
  const visible = share(false);
  await assert.rejects(visible.context.publishViaDialog('our-conversation', ''), /공유 버튼/);
});
