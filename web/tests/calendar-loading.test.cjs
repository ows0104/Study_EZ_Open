const { test } = require('node:test');
const assert = require('node:assert/strict');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const base = process.env.CALENDAR_TEST_URL || 'http://127.0.0.1:5198/tests/calendar-loading.html';

// 2026-11 개편: 회독·학습률은 늘 보인다(토글 없음). 첫 화면 요청은 그대로 두고, 그린 뒤 보이는 범위만 이어 받는다.
const learning = r => r.includes('include_cards=false');

test('startup loads metadata first; learning follows for the visible range; bundles stay opt-in and scoped', async () => {
  const browser = await chromium.launch({ headless: true, channel: process.env.PLAYWRIGHT_CHANNEL || 'chrome' });
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  const requests = () => page.evaluate(() => window.calendarTest.requests);
  try {
    await page.goto(base, { waitUntil: 'domcontentloaded' });
    await page.getByRole('button', { name: /시간표 강의 0/ }).waitFor();
    const first = await requests();
    assert.deepEqual(first.slice(0, 2).sort(), ['/api/me', '/api/timetable?include_study=false'].sort());
    // 그 뒤에 나가는 것은 보이는 범위의 학습률과 오늘 복습 수뿐이다.
    // 보이는 주의 족보 요약(2026-12-09-jokbo-panel-instant)도 같이 나간다.
    assert(first.slice(2).every(r => learning(r) || r === '/api/timetable/study-progress' || r === '/api/jokbo/summaries'), first.join(', '));
    const modules = await page.evaluate(() => performance.getEntriesByType('resource').map(r => r.name));
    assert(!modules.some(url => /\/(EventPanel|LecturePage)\.tsx/.test(url)));
    await page.evaluate(() => { window.dispatchEvent(new Event('focus')); window.dispatchEvent(new Event('focus')); });
    assert.equal((await requests()).filter(r => r.startsWith('/api/timetable?include_study=false')).length, 1);
    await page.waitForFunction(() => window.calendarTest.requests.some(r => r.includes('include_cards=false')));
    let enriched = (await requests()).filter(learning);
    assert.equal(enriched.length, 1);
    assert.match(enriched[0], /start=2026-10-12&end=2026-10-16/);
    assert.equal(await page.getByRole('button', { name: /시간표 강의 0/ }).count(), 1);
    await page.evaluate(() => window.calendarTest.release());
    await page.locator('.chip-learning-value').filter({ hasText: '복습 50%' }).waitFor({ state: 'attached' });
    await page.getByRole('button', { name: '다음', exact: true }).click();
    await page.getByRole('button', { name: /시간표 강의 1/ }).waitFor();
    await page.waitForFunction(() => window.calendarTest.requests.filter(r => r.includes('include_cards=false')).length === 2);
    assert.match((await requests()).filter(learning)[1], /start=2026-10-19&end=2026-10-23/);
    await page.evaluate(() => window.calendarTest.release());
    // 2026-11-07: 캘린더 머리의 「덱 모아받기 보기」는 관리자에게도 없앴다. 2026-12-08: 패널의 블럭 덱 받기도 없앴다.
    assert.equal(await page.getByRole('button', { name: /덱 모아받기/ }).count(), 0);
    await page.getByRole('button', { name: '이전', exact: true }).click();
    await page.getByRole('button', { name: /시간표 강의 0/ }).click();
    await page.getByRole('heading', { name: /시간표 강의 0/ }).waitFor();
    // 2026-12-08(panel-make-buttons): 관리자 묶음은 없다. 관리자에게는 예습 대화·예습 퀴즈·복습 퀴즈 줄 단추 오른쪽에 점선 「만들기」가 선다.
    // 강의 정보는 「더 보기」 밖 본문에 접혀 있다.
    assert.equal(await page.getByText('관리자', { exact: true }).count(), 0);
    await page.locator('.step-make').first().waitFor();
    assert.equal(await page.locator('.step-make').count() >= 3, true);
    assert((await requests()).some(r => r === '/api/lectures/subject/run-0'));
    assert.equal(await page.locator('.panel-more .panel-info-fold').count(), 0);
    await page.getByText('강의 정보', { exact: true }).click();
    await page.getByRole('link', { name: '강의 화면 전체 보기 →', exact: true }).waitFor();
    assert.equal(await page.getByText(/덱 받기|덱 다운로드/).count(), 0);
    assert.equal((await requests()).filter(r => r.startsWith('/api/bundles/decks')).length, 0);
    await page.setViewportSize({ width: 390, height: 844 });
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
    assert.deepEqual(errors, []);
  } finally { await browser.close(); }
});

test('jokbo slot is drawn from the prefetched week summaries; no jokbo means a disabled button', async () => {
  // 2026-12-09-jokbo-panel-instant: 패널을 열면 족보 칸이 잠깐 없다가 생겼다. 칸 하나의 요약 요청은 이 fixture에서 답하지 않는다.
  const browser = await chromium.launch({ headless: true, channel: process.env.PLAYWRIGHT_CHANNEL || 'chrome' });
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  try {
    await page.goto(base + '?student', { waitUntil: 'domcontentloaded' });
    await page.waitForFunction(() => window.calendarTest.requests.includes('/api/jokbo/summaries'));
    await page.getByRole('button', { name: /시간표 강의 0/ }).click();
    await page.locator('.event-panel', { hasText: '시간표 강의 0' }).waitFor();
    await page.locator('.panel-group.is-jokbo a.action-button', { hasText: '▶ 풀기' }).waitFor({ timeout: 3000 });
    assert.equal(await page.locator('.panel-group.is-jokbo .is-disabled').count(), 0);
    await page.getByRole('button', { name: '닫기', exact: true }).click();
    await page.getByRole('button', { name: '다음', exact: true }).click();
    await page.getByRole('button', { name: /시간표 강의 1/ }).click();
    await page.locator('.event-panel', { hasText: '시간표 강의 1' }).waitFor();
    await page.locator('.panel-group.is-jokbo .action-button.is-disabled[aria-disabled="true"]').waitFor({ timeout: 3000 });
    assert.equal(await page.locator('.panel-group.is-jokbo a').count(), 0);
    assert.deepEqual(errors, []);
  } finally { await browser.close(); }
});

test('failed learning leaves timetable usable and retryable; students never load bundle lists', async () => {
  const browser = await chromium.launch({ headless: true, channel: process.env.PLAYWRIGHT_CHANNEL || 'chrome' });
  const page = await browser.newPage();
  try {
    await page.goto(base + '?student&learningFail', { waitUntil: 'domcontentloaded' });
    await page.getByRole('button', { name: /시간표 강의 0/ }).waitFor();
    assert.equal(await page.getByRole('button', { name: /덱 모아받기/ }).count(), 0);
    await page.getByRole('alert').filter({ hasText: '학습률 조회 실패' }).waitFor();
    assert.equal(await page.getByRole('button', { name: /시간표 강의 0/ }).count(), 1);
    await page.getByRole('button', { name: '다시 시도', exact: true }).click();
    await page.waitForFunction(() => window.calendarTest.requests.filter(r => r.includes('include_cards=false')).length === 2);
    await page.evaluate(() => window.calendarTest.release());
    await page.locator('.chip-learning-value').filter({ hasText: '복습 50%' }).waitFor({ state: 'attached' });
    assert.equal(await page.getByRole('alert').count(), 0);
    assert.equal(await page.evaluate(() => window.calendarTest.requests.filter(r => r.startsWith('/api/bundles/decks')).length), 0);
  } finally { await browser.close(); }
});

test('changing a visible week cancels stale learning; there is no month view', async () => {
  const browser = await chromium.launch({ headless: true, channel: process.env.PLAYWRIGHT_CHANNEL || 'chrome' });
  const page = await browser.newPage();
  try {
    await page.goto(base + '?student', { waitUntil: 'domcontentloaded' });
    await page.waitForFunction(() => window.calendarTest.requests.filter(r => r.includes('include_cards=false')).length === 1);
    await page.getByRole('button', { name: '다음', exact: true }).click();
    await page.waitForFunction(() => window.calendarTest.requests.filter(r => r.includes('include_cards=false')).length === 2);
    await page.evaluate(() => window.calendarTest.release());
    assert.equal(await page.locator('.chip-learning-value').filter({ hasText: '복습 50%' }).count(), 0);
    await page.evaluate(() => window.calendarTest.release());
    await page.locator('.chip-learning-value').filter({ hasText: '복습 50%' }).waitFor({ state: 'attached' });
    // 2026-11-07: 주/월 전환 없이 날짜 줄 양끝 화살표. 「오늘」 단추는 2026-12-08 사용자 「조금 불편한 거 같아」로 머리 오른쪽에 되살렸다.
    assert.equal(await page.getByRole('button', { name: '월', exact: true }).count(), 0);
    assert.equal(await page.getByRole('button', { name: '오늘', exact: true }).count(), 1);
    // 화면 높이에 맞춰 한 주가 스크롤 없이 들어간다.
    const grid = page.locator('.week-calendar');
    assert.equal(await grid.evaluate(el => el.scrollHeight > el.clientHeight + 1), false);
    assert.equal(await page.getByRole('alert').count(), 0);
  } finally { await browser.close(); }
});

// 2026-12-06: 공통 대화에서 이어 물은 내 대화가 저장돼 있으면 「읽기」가 그것을 연다. 줄에 「공통 대화 ↗」 링크는 없다(원본은 더 보기 안).
for (const [query, read] of [['share', 'https://chatgpt.com/share/common-0'], ['chat', 'https://chatgpt.com/c/mine-0']]) {
  test(`preview talk row opens ${query === 'chat' ? 'my continued chat' : 'the common chat'}`, async () => {
    const browser = await chromium.launch({ headless: true, channel: process.env.PLAYWRIGHT_CHANNEL || 'chrome' });
    const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
    page.on('request', r => { if (r.url().includes('preview-open')) r.abort?.(); });
    try {
      await page.goto(`${base}?student&${query}`, { waitUntil: 'domcontentloaded' });
      await page.getByRole('button', { name: /시간표 강의 0/ }).click();
      const readLink = page.getByRole('link', { name: '↗ 읽기' });
      await readLink.waitFor();
      assert.equal(await readLink.getAttribute('href'), read);
      assert.equal(await page.getByRole('link', { name: '공통 대화 ↗' }).count(), 0);
      assert.equal(await page.getByRole('button', { name: '개인 대화 만들기' }).count(), 0);
      // 학생에게는 만들기 단추도, 더 보기의 예습 대화 만들기·고치기도 없다(2026-12-08).
      assert.equal(await page.locator('.step-make').count(), 0);
      assert.equal(await page.getByText('예습 대화 만들기 · 고치기').count(), 0);
    } finally { await browser.close(); }
  });
}
