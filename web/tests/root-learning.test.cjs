const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');const path=require('node:path');
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const url=process.env.ROOT_TEST_URL||'http://127.0.0.1:5193/tests/root-learning.html';
const ratings=['Again','Hard','Good','Easy'];
// 기존 검사는 문항 타이머(기본 켜짐)를 끄고 돈다. 타이머 검사만 {timer:true}로 켠다.
async function contextFor(browser,{timer,...options}={}){const context=await browser.newContext(options);context.setDefaultTimeout(15000);
 if(!timer)await context.addInitScript(()=>localStorage.setItem('studyez:quiz-timer','off'));return context;}
async function enabled(page,name){await page.getByRole('button',{name,exact:false}).waitFor();await page.waitForFunction(name=>[...document.querySelectorAll('button')].some(b=>b.textContent.startsWith(name)&&!b.disabled),name);}
// 들어오면 언제나 정리 화면이 먼저다(2026-11-12). 진행 중 회차는 「오늘 학습 재개」로 이어 푼다.
async function resume(page){await page.getByRole('button',{name:/^오늘 학습 재개/}).click();}
async function allRatings(page){for(const r of ratings){await enabled(page,r);assert.equal(await page.getByRole('button',{name:new RegExp('^'+r)}).isEnabled(),true);}}
async function screenshot(page,name){if(process.env.ROOT_TEST_OUTPUT){fs.mkdirSync(process.env.ROOT_TEST_OUTPUT,{recursive:true});await page.screenshot({path:path.join(process.env.ROOT_TEST_OUTPUT,name+'.png'),fullPage:true});}}

test('actual API: no textbox, preserved drafts/retries/conflicts, four ratings, PDF page, graph and undo',async()=>{
 const browser=await chromium.launch({headless:true,channel:'chrome'});const context=await contextFor(browser);
 await context.route('**/api/me',r=>r.fulfill({json:{id:'a',email:'a@example.com',isApproved:true,isAdmin: false, canManage: false}}));
 const page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
 const draft='studyez:root-draft:["","test","demo"]:["v1","task1"]';
 await page.addInitScript(key=>{if(localStorage.getItem(key)===null)localStorage.setItem(key,'retired draft preserved');},draft);
 let lose=true;const attempts=[];
 await context.route('**/api/root-learning/sessions/*/events',async route=>{
   const body=route.request().postDataJSON();if(body.kind==='reveal')attempts.push(body);
   if(lose&&body.kind==='reveal'){lose=false;const result=await route.fetch();assert.equal(result.status(),200);return route.fulfill({status:503,json:{detail:'저장 응답 유실'}});}
   return route.continue();
 });
 try{
   await page.goto(url);await page.getByText('학습 현황·자료 범위',{exact:true}).click();await page.getByText(/한국시간 04:00/).waitFor();
   await page.getByRole('button',{name:'오늘 학습 시작'}).click();await enabled(page,'답 보기');
   assert.equal(await page.locator('textarea').count(),0);await page.reload();await page.getByRole('button',{name:'오늘 학습 재개 카드 3개'}).waitFor();assert.equal(await page.getByRole('button',{name:'답 보기'}).count(),0,'entering never jumps into the open session');await page.getByRole('button',{name:'뒤로'}).waitFor();await screenshot(page,'resume-start');await resume(page);await enabled(page,'답 보기');
   assert.equal(await page.evaluate(key=>localStorage.getItem(key),draft),'retired draft preserved');
   const other=await context.newPage();await other.goto(url);await resume(other);await enabled(other,'답 보기');
   await page.getByRole('heading',{name:'문항 1 / 3'}).focus();await page.keyboard.press('Space');
   await page.getByRole('button',{name:'같은 요청 다시 저장'}).waitFor();
   await other.getByRole('button',{name:/^답 보기/}).click();await other.getByRole('button',{name:'보관 응답 확인 후 서버 기록 불러오기'}).waitFor();
   await other.close();await page.reload();await page.getByRole('button',{name:'같은 요청 다시 저장'}).click();
   await page.getByRole('button',{name:'보관 응답 확인 후 서버 기록 불러오기'}).click();
   assert.deepEqual(attempts[2],attempts[0]);await allRatings(page);
   assert.equal(await page.evaluate(key=>localStorage.getItem(key),draft),'retired draft preserved');
   const slide=page.getByRole('img',{name:'two-pages.pdf · PDF 2쪽',exact:true});await slide.waitFor();
   assert.equal(await slide.evaluate(img=>img.complete&&img.naturalWidth>300),true);
   await screenshot(page,'restored-answer-desktop');
   await page.getByRole('button',{name:/^Hard/}).click();await page.getByText('Synthetic question 2?',{exact:true}).waitFor();
   await enabled(page,'되돌리기');await page.getByRole('heading',{name:'문항 2 / 3'}).focus();await page.keyboard.press('z');
   await page.getByText('Synthetic question 1?',{exact:true}).waitFor();await allRatings(page);await page.keyboard.press('3');
   await page.getByText('Synthetic question 2?',{exact:true}).waitFor();await page.getByText('더 보기',{exact:true}).click();
   await page.getByRole('button',{name:'답만 보기',exact:true}).click();await allRatings(page);
   // 풀이 화면의 버튼은 문항 지도다(2026-12-01-question-map-split). 준비된 문항이 전부 그려지고, 고르면 옆에 전문이 나온다.
   await page.getByRole('button',{name:'문항 지도',exact:true}).click();await page.getByRole('heading',{name:'문항 지도',exact:true}).waitFor();
   assert.equal(await page.locator('.mq-qmap-node').count(),3);await page.locator('.mq-qmap-node').first().click();
   await page.locator('.mq-qmap-panel').waitFor();await page.locator('.mq-qmap-panel').getByRole('button',{name:'닫기'}).click();
   await page.getByRole('button',{name:'개념 지도',exact:true}).click();await page.getByRole('heading',{name:'개념 지도',exact:true}).waitFor();
   // Lane view: every topic is on screen at a readable scale before any click; questions are status dots.
   // B has no question of its own but is in the hierarchy (A → B/C/D), so it is a topic too (2026-11-09).
   const graph=page.getByRole('group',{name:'개념 트리'});assert.equal(await graph.locator('.mq-lane-node').count(),4);
   assert.equal(await graph.locator('.mq-lane-dots i').count(),3);
   assert.equal(await page.locator('.main-quiz-tree-stage').evaluate(stage=>{const s=stage.getBoundingClientRect();
     return [...stage.querySelectorAll('[data-node]')].every(n=>{const r=n.getBoundingClientRect();return r.left>=s.left&&r.right<=s.right&&r.top>=s.top&&r.bottom<=s.bottom;});}),true);
   assert.ok(await graph.evaluate(w=>new DOMMatrix(getComputedStyle(w).transform).a)>=0.6);
   // Only the map: no title/notes/search/legend row above it, it fills the window, and the page does not scroll.
   assert.deepEqual(await page.locator('.main-quiz-map').evaluate(m=>[...m.children].filter(c=>!c.classList.contains('sr-only')).map(c=>c.className)),['main-quiz-tree-frame']);
   // The map is the whole content column: flush with the left menu, the right edge, the top and the bottom (2026-11-09).
   assert.deepEqual(await page.evaluate(()=>{const f=document.querySelector('.main-quiz-tree-frame').getBoundingClientRect(),side=document.querySelector('.sidebar').getBoundingClientRect();
     // Above it is only what this test keeps on purpose (the preserved-conflict line); otherwise the window top.
     const above=document.querySelector('.main-quiz-map').previousElementSibling;
     return [Math.round(f.left-side.right),Math.round(innerWidth-f.right),Math.round(f.top-(above?above.getBoundingClientRect().bottom:0)),Math.round(innerHeight-f.bottom),document.documentElement.scrollHeight<=innerHeight+1];}),[0,0,0,0,true]);
   // The panel sits beside the map, never over it, and the picked topic stays inside the map area.
   await graph.getByRole('button',{name:/^주제 A ·/}).click();await page.getByRole('heading',{name:'A',exact:true}).waitFor();
   assert.equal(await page.evaluate(()=>{const s=document.querySelector('.main-quiz-tree-stage').getBoundingClientRect(),
     p=document.querySelector('.main-quiz-tree-panel').getBoundingClientRect(),n=document.querySelector('[data-node="c:A"]').getBoundingClientRect();
     return (p.left>=s.right-1||p.right<=s.left+1)&&n.left>=s.left&&n.right<=s.right&&n.top>=s.top&&n.bottom<=s.bottom;}),true);
   assert.equal(await graph.getByRole('button',{name:/^주제 A ·/}).getAttribute('aria-expanded'),'true');
   await graph.getByRole('button',{name:/^주제 C ·/}).click();await graph.getByRole('button',{name:/^주제 C ·/}).click();
   assert.equal(await graph.getByRole('button',{name:/^주제 C ·/}).getAttribute('aria-expanded'),'false');
   await page.getByRole('switch',{name:'문항 펼치기',exact:true}).click();assert.equal(await graph.locator('.mq-lane-q').count(),3);
   await screenshot(page,'concept-map-desktop');await page.setViewportSize({width:390,height:844});
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);await screenshot(page,'concept-map-mobile');
   await page.getByRole('button',{name:'문제로 돌아가기',exact:true}).click();await allRatings(page);
   await screenshot(page,'restored-answer-mobile');await page.getByRole('heading',{name:'문항 2 / 3'}).focus();await page.keyboard.press('4');
   await page.getByText('Synthetic question 3?',{exact:true}).waitFor();await enabled(page,'답 보기');await page.getByRole('heading',{name:'문항 3 / 3'}).focus();await page.keyboard.press('Space');
   await allRatings(page);await page.keyboard.press('1');await page.getByRole('heading',{name:'오늘 학습 완료!'}).waitFor();
   await page.getByText('학습 기록·남은 범위',{exact:true}).click();assert.match(await page.getByRole('region',{name:'복습 퀴즈 학습 현황'}).innerText(),/전체 카드 3장 · 본 카드 3장/);
   assert.deepEqual(errors,[]);
 }catch(error){await screenshot(page,'failure');console.error((await page.locator('body').innerText()).slice(0,3500));throw error;}finally{await browser.close();}
});

test('map from start, PDF failure and modal do not block four self-ratings',async()=>{
 const browser=await chromium.launch({headless:true,channel:'chrome'});
 try{
   const context=await contextFor(browser,{extraHTTPHeaders:{'X-Root-Test-User':'map-first'}}),page=await context.newPage();
   // From the start screen the map is read per lecture and no session is opened (2026-11-12).
   let starts=0;
   await context.route('**/api/root-learning/lectures/test/demo/sessions',route=>{if(route.request().method()==='POST')starts++;return route.continue();});
   await context.route('**/api/root-learning/lectures/test/demo/map',async route=>{
     const response=await route.fetch(),map=await response.json();
     map.concepts.push(...Array.from({length:126},(_,i)=>({concept_id:'large-'+i,label:'Synthetic concept '+i,parent_ids:[]})));
     map.currentConceptIds=['A'];return route.fulfill({json:map});
   });
   await page.goto(url);await page.getByRole('button',{name:'문항 지도',exact:true}).click();await page.getByRole('heading',{name:'문항 지도',exact:true}).waitFor();await page.getByRole('button',{name:'개념 지도',exact:true}).click();
   // From the start screen the map opens without drawing the question screen on the way (2026-11-09).
   const sawQuestion=page.waitForSelector('text=Synthetic question',{timeout:4000}).then(()=>true,()=>false);
   await page.getByRole('heading',{name:'개념 지도',exact:true}).waitFor();
   // Isolated labels (the 126 synthetic concepts: no parent, child, question or link) are not tree nodes:
   // lecture + 4 hierarchy topics (A, B, C, D) and the current topic's question row.
   const graph=page.getByRole('group',{name:'개념 트리'});assert.equal(await graph.getByRole('button').count(),6);
   assert.equal(await graph.getByRole('button',{name:/현재 문제$/}).count(),1);
   await graph.getByRole('button',{name:/^주제 D ·/}).click();await graph.getByRole('button',{name:/^문항 Synthetic target 3 ·/}).click();
   await page.getByRole('complementary',{name:'선택한 항목'}).getByRole('heading',{name:'Synthetic target 3'}).waitFor();
   // Moving and zooming are back: the 확대 button and the wheel change the view.
   const before=await graph.getAttribute('style');await page.getByRole('button',{name:'확대',exact:true}).click();
   const zoomed=await graph.getAttribute('style');assert.notEqual(zoomed,before);
   const s=await page.locator('.main-quiz-tree-stage').boundingBox();await page.mouse.move(s.x+s.width/2,s.y+s.height/2);await page.mouse.wheel(0,-300);
   assert.notEqual(await graph.getAttribute('style'),zoomed);
   assert.deepEqual(await page.locator('.main-quiz-tree-frame').evaluate(e=>{const f=e.getBoundingClientRect(),side=document.querySelector('.sidebar').getBoundingClientRect();
     return [Math.round(f.left-side.right),Math.round(innerWidth-f.right),Math.round(f.top),Math.round(innerHeight-f.bottom)];}),[0,0,0,0]);
   assert.equal(await sawQuestion,false);assert.equal(starts,0);
   await page.getByRole('button',{name:'오늘 추천으로 돌아가기',exact:true}).click();
   await page.getByRole('button',{name:/^오늘 학습 시작/}).click();await enabled(page,'답 보기');assert.equal(starts,1);await page.getByRole('button',{name:/^답 보기/}).click();await allRatings(page);
   await page.getByRole('img',{name:'two-pages.pdf · PDF 2쪽',exact:true}).waitFor();await page.getByRole('button',{name:'two-pages.pdf · PDF 2쪽 크게 보기'}).click();
   await page.getByRole('dialog').waitFor();await page.keyboard.press('3');assert.match(await page.getByRole('heading',{name:/문항/}).innerText(),/1 \/ 3/);
   await page.keyboard.press('Escape');await page.getByRole('heading',{name:'문항 1 / 3'}).focus();await page.keyboard.press('4');await page.getByText('Synthetic question 2?',{exact:true}).waitFor();
   await context.close();
   const failure=await contextFor(browser,{extraHTTPHeaders:{'X-Root-Test-User':'pdf-failure'}});await failure.route('**/api/root-learning/lectures/*/*/sources/**',r=>r.fulfill({status:404,body:'missing fixture'}));
   const broken=await failure.newPage();await broken.goto(url);await broken.getByRole('button',{name:'오늘 학습 시작'}).click();await enabled(broken,'답 보기');await broken.getByRole('button',{name:/^답 보기/}).click();
   await broken.getByRole('alert').filter({hasText:'참고 슬라이드를 불러오지 못했습니다.'}).waitFor();await allRatings(broken);
   assert.match(await broken.getByRole('link',{name:'원본 열기',exact:true}).getAttribute('href'),/#page=2$/);await failure.close();
 }finally{await browser.close();}
});

test('stored conflict from an earlier refused start does not keep the map closed (2026-11-12)',async()=>{
 const browser=await chromium.launch({headless:true,channel:'chrome'});
 try{
   const context=await contextFor(browser,{extraHTTPHeaders:{'X-Root-Test-User':'conflict-map'}});
   const key='studyez:root-write:["","test","demo"]:old-start';
   await context.addInitScript(key=>{if(!localStorage.getItem(key))localStorage.setItem(key,JSON.stringify({requestId:'old-start',
     path:'/api/root-learning/lectures/test/demo/sessions',body:{requestId:'old-start'},conflict:true}));},key);
   let starts=0;
   await context.route('**/api/root-learning/lectures/test/demo/sessions',route=>{if(route.request().method()==='POST')starts++;return route.continue();});
   const page=await context.newPage();await page.goto(url);
   await page.getByRole('button',{name:'보관 응답 확인 후 서버 기록 불러오기'}).waitFor();
   await page.getByRole('button',{name:'문항 지도',exact:true}).click();await page.getByRole('heading',{name:'문항 지도',exact:true}).waitFor();await page.getByRole('button',{name:'개념 지도',exact:true}).click();await page.getByRole('heading',{name:'개념 지도',exact:true}).waitFor();
   assert.equal(starts,0);
 }finally{await browser.close();}
});

test('blocked storage and malformed requests prevent untracked writes',async()=>{
 const browser=await chromium.launch({headless:true,channel:'chrome'});let posts=0;
 try{
  const context=await contextFor(browser,{extraHTTPHeaders:{'X-Root-Test-User':'storage-user'}});
  await context.route('**/api/root-learning/lectures/test/demo/sessions',route=>{if(route.request().method()==='POST')posts++;return route.continue();});
  const page=await context.newPage();await page.goto(url);await page.getByRole('button',{name:'오늘 학습 시작'}).waitFor();
  await page.evaluate(()=>{Storage.prototype.setItem=()=>{throw new Error('Storage blocked');};});await page.getByRole('button',{name:'오늘 학습 시작'}).click();
  await page.getByRole('alert').filter({hasText:'이 브라우저에 보관하지 못했습니다.'}).waitFor();assert.equal(posts,0);await context.close();
  const corrupt=await contextFor(browser,{extraHTTPHeaders:{'X-Root-Test-User':'corrupt-user'}});const key='studyez:root-write:["","test","demo"]:broken';
  await corrupt.addInitScript(key=>localStorage.setItem(key,'{broken'),key);const broken=await corrupt.newPage();await broken.goto(url);
  await broken.getByRole('alert').filter({hasText:'원본을 보존했으며 새 저장은 중지했습니다.'}).waitFor();
  assert.equal(await broken.getByRole('button',{name:'오늘 학습 시작'}).isDisabled(),true);assert.equal(await broken.evaluate(key=>localStorage.getItem(key),key),'{broken');await corrupt.close();
 }finally{await browser.close();}
});

test('answers and next questions draw at once while saving is slow; PDF reads ranges only',async()=>{
 const browser=await chromium.launch({headless:true,channel:'chrome'});
 try{
  const context=await contextFor(browser,{extraHTTPHeaders:{'X-Root-Test-User':'slow-save'}});
  const sources=[];let sessionReads=0;
  await context.route('**/api/root-learning/sessions/*/events',async route=>{await new Promise(r=>setTimeout(r,1500));return route.continue();});
  context.on('request',request=>{
    if(request.method()!=='GET')return;
    if(/\/api\/root-learning\/lectures\/[^/]+\/[^/]+\/sources\//.test(request.url()))sources.push(request.headers()['range']??'');
    if(/\/api\/root-learning\/sessions\/[^/?]+$/.test(request.url()))sessionReads++;
  });
  const page=await context.newPage();
  const prepared=page.waitForResponse(r=>r.url().includes('/prepare?')&&r.status()===200);
  await page.goto(url);await page.getByRole('button',{name:'오늘 학습 시작'}).click();await enabled(page,'답 보기');await prepared;
  await page.getByRole('img',{name:'two-pages.pdf · PDF 2쪽',exact:true}).count();
  const quick=async(step,ready)=>{const t=Date.now();await step();await ready();const ms=Date.now()-t;assert.ok(ms<1000,`drew in ${ms}ms, not after the 1.5s save`);};
  await page.getByRole('heading',{name:'문항 1 / 3'}).focus();
  await quick(()=>page.keyboard.press('Space'),()=>enabled(page,'Good'));
  await page.getByRole('img',{name:'two-pages.pdf · PDF 2쪽',exact:true}).waitFor();
  const reads=sessionReads;
  await quick(()=>page.keyboard.press('3'),()=>page.getByText('Synthetic question 2?',{exact:true}).waitFor());
  await quick(()=>page.keyboard.press('Space'),()=>enabled(page,'Good'));
  await quick(()=>page.keyboard.press('2'),()=>page.getByText('Synthetic question 3?',{exact:true}).waitFor());
  assert.equal(sessionReads,reads,'no session read between actions');
  await page.keyboard.press('Space');await enabled(page,'Easy');await page.keyboard.press('4');
  await page.getByRole('heading',{name:'오늘 학습 완료!'}).waitFor();
  await page.getByText('학습 기록·남은 범위',{exact:true}).click();
  assert.match(await page.getByRole('region',{name:'복습 퀴즈 학습 현황'}).innerText(),/전체 카드 3장 · 본 카드 3장/);
  // 추가 학습(2026-12-01-card-count-today-all): 마친 뒤 본 카드를 다시 푸는 회차가 열린다.
  await page.getByRole('button',{name:'추가 학습'}).click();await enabled(page,'답 보기');
  assert.equal(await page.evaluate(()=>Object.keys(localStorage).filter(k=>k.startsWith('studyez:root-write:')).length),0,'every write confirmed');
  assert.ok(sources.length>0);assert.deepEqual(sources.filter(r=>!/^bytes=\d+-\d+$/.test(r)),[],'no full-file GET of the PDF');
  await context.close();
 }finally{await browser.close();}
});

test('내 중요도: change it while solving, keep it on reload, then 원래대로 (2026-11-09)',async()=>{
 const browser=await chromium.launch({headless:true,channel:'chrome'});
 try{
  const context=await contextFor(browser,{extraHTTPHeaders:{'X-Root-Test-User':'tier-user'}});const puts=[];
  context.on('request',r=>{if(r.method()==='PUT'&&r.url().includes('/tier'))puts.push(r.postDataJSON());});
  const page=await context.newPage();await page.goto(url);await page.getByRole('button',{name:'오늘 학습 시작'}).click();await enabled(page,'답 보기');
  const select=page.getByRole('combobox',{name:'내 문제 중요도'});
  assert.equal(await select.inputValue(),'Core');assert.equal(await page.getByRole('button',{name:'원래대로'}).count(),0);
  await page.getByText('목표 85%',{exact:true}).waitFor();
  await select.selectOption('Optional');await page.getByText('내 중요도를 Optional로 저장했습니다.',{exact:true}).waitFor();
  assert.equal(puts.length,1);assert.equal(puts[0].tier,'Optional');
  await page.getByText('목표 55%',{exact:true}).waitFor();
  await page.getByRole('heading',{name:'문항 1 / 3'}).focus();await page.keyboard.press('Space');await enabled(page,'Good');
  await page.keyboard.press('3');await page.getByText('Synthetic question 2?',{exact:true}).waitFor();
  assert.equal(await select.inputValue(),'Core','the next question keeps its own tier');
  await page.keyboard.press('z');await page.getByText('Synthetic question 1?',{exact:true}).waitFor();
  await page.waitForFunction(()=>!Object.keys(localStorage).some(k=>k.startsWith('studyez:root-write:')));
  await page.reload();await resume(page);await page.getByText('Synthetic question 1?',{exact:true}).waitFor();
  assert.equal(await select.inputValue(),'Optional','the tier is the server\'s, not the page\'s');
  await screenshot(page,'personal-tier-desktop');
  await page.getByRole('button',{name:'원래대로'}).click();await page.getByText('원래 중요도로 되돌렸습니다.',{exact:false}).waitFor();
  assert.equal(await select.inputValue(),'Core');assert.equal(puts.at(-1).tier,null);
  await context.close();
 }finally{await browser.close();}
});

test('clicked toggles stay the default after reload: menu collapse and map question/link toggles (2026-11-11)',async()=>{
 const browser=await chromium.launch({headless:true,channel:'chrome'});const context=await contextFor(browser,{extraHTTPHeaders:{'X-Root-Test-User':'prefs-user'}});
 await context.route('**/api/me',r=>r.fulfill({json:{id:'a',email:'a@example.com',isApproved:true,isAdmin: false, canManage: false}}));
 const page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
 const openMap=async()=>{await page.getByRole('button',{name:'문항 지도',exact:true}).click();await page.getByRole('heading',{name:'문항 지도',exact:true}).waitFor();await page.getByRole('button',{name:'개념 지도',exact:true}).click();await page.getByRole('heading',{name:'개념 지도',exact:true}).waitFor();};
 try{
   await page.goto(url);await page.getByRole('button',{name:'오늘 학습 시작'}).click();await enabled(page,'답 보기');
   await page.getByRole('button',{name:'메뉴 접기'}).click();await openMap();
   await page.getByRole('switch',{name:'문항 펼치기'}).click();await page.getByRole('switch',{name:'연결선 전체'}).click();
   await page.reload();await resume(page);await page.getByRole('button',{name:'메뉴 펼치기'}).waitFor();
   await enabled(page,'답 보기');await openMap();
   assert.equal(await page.getByRole('switch',{name:'문항 펼치기'}).getAttribute('aria-checked'),'true');
   assert.equal(await page.getByRole('switch',{name:'연결선 전체'}).getAttribute('aria-checked'),'true');
   await page.getByRole('switch',{name:'문항 펼치기'}).click();await page.reload();await resume(page);await enabled(page,'답 보기');await openMap();
   assert.equal(await page.getByRole('switch',{name:'문항 펼치기'}).getAttribute('aria-checked'),'false');
   assert.deepEqual(errors,[]);
 }finally{await browser.close();}
});

test('exclude draws the next question at once while saving is slow, and Z brings it back (2026-12-05-exclude-instant)',async()=>{
 const browser=await chromium.launch({headless:true,channel:'chrome'});
 try{
  const context=await contextFor(browser,{extraHTTPHeaders:{'X-Root-Test-User':'slow-exclude'}});
  let sessionReads=0;const kinds=[];
  await context.route('**/api/root-learning/sessions/*/events',async route=>{kinds.push(route.request().postDataJSON().kind);
    await new Promise(r=>setTimeout(r,1500));return route.continue();});
  context.on('request',request=>{if(request.method()==='GET'&&/\/api\/root-learning\/sessions\/[^/?]+$/.test(request.url()))sessionReads++;});
  const page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
  const q=n=>page.getByText(`Synthetic question ${n}?`,{exact:true});
  const key=async k=>{await page.getByRole('heading',{name:/^문항 /}).focus();await page.keyboard.press(k);};
  const quick=async(step,ready)=>{const t=Date.now();await step();await ready();const ms=Date.now()-t;assert.ok(ms<1000,`drew in ${ms}ms, not after the 1.5s save`);};
  const prepared=page.waitForResponse(r=>r.url().includes('/prepare?')&&r.status()===200);
  await page.goto(url);await page.getByRole('button',{name:'오늘 학습 시작'}).click();await enabled(page,'답 보기');await prepared;
  const reads=sessionReads;
  await quick(()=>key('Delete'),()=>q(2).waitFor());
  await page.getByRole('heading',{name:'문항 2 / 3'}).waitFor();
  // Z: 제외도 바로 되돌아간다.
  await quick(()=>key('z'),()=>q(1).waitFor());await enabled(page,'답 보기');
  await quick(()=>key('Delete'),()=>q(2).waitFor());
  await quick(()=>key('Space'),()=>enabled(page,'Good'));
  await quick(()=>key('3'),()=>q(3).waitFor());
  assert.equal(sessionReads,reads,'no session read between actions');
  // 서버 기록도 같은 자리다: 다시 열면 3번, 제외한 1번은 안 나온다.
  await page.waitForFunction(()=>!Object.keys(localStorage).some(k=>k.startsWith('studyez:root-write:')));
  assert.deepEqual(kinds,['exclude','undo','exclude','reveal','rate']);
  await page.reload();await resume(page);await enabled(page,'답 보기');await q(3).waitFor();
  await page.getByRole('heading',{name:'문항 3 / 3'}).waitFor();
  await key('Space');await enabled(page,'Good');await key('3');await page.getByRole('heading',{name:'오늘 학습 완료!'}).waitFor();
  assert.deepEqual(errors,[]);
  await context.close();
 }finally{await browser.close();}
});

test('Z undoes every reveal and rating step by step from any screen, also after reload (2026-11-11)',async()=>{
 const browser=await chromium.launch({headless:true,channel:'chrome'});const context=await contextFor(browser,{extraHTTPHeaders:{'X-Root-Test-User':'undo-user'}});
 await context.route('**/api/me',r=>r.fulfill({json:{id:'a',email:'a@example.com',isApproved:true,isAdmin: false, canManage: false}}));
 const page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
 const q=n=>page.getByText(`Synthetic question ${n}?`,{exact:true});
 const answerShown=()=>page.locator('.quiz-grade').count().then(n=>n===4);
 const undo=page.getByRole('button',{name:/^되돌리기/});
 const key=async k=>{await page.getByRole('heading',{name:/^문항 /}).focus();await page.keyboard.press(k);};
 try{
   await page.goto(url);await page.getByRole('button',{name:'오늘 학습 시작'}).click();await enabled(page,'답 보기');
   assert.equal(await undo.isDisabled(),true);
   await key('Space');await allRatings(page);await key('3');await q(2).waitFor();
   await key('Space');await allRatings(page);
   // On an answer screen of a later question Z is available (it used to be cleared by this reveal).
   await enabled(page,'되돌리기');await key('z');await enabled(page,'답 보기');assert.equal(await answerShown(),false);await q(2).waitFor();
   await key('z');await q(1).waitFor();await allRatings(page);
   await key('z');await enabled(page,'답 보기');assert.equal(await answerShown(),false);
   await page.waitForFunction(()=>[...document.querySelectorAll('button')].find(b=>b.textContent.startsWith('되돌리기'))?.disabled);
   // Forward again, then the server's own record (reload) still undoes as far back.
   await key('Space');await allRatings(page);await key('2');await q(2).waitFor();await key('Space');await allRatings(page);
   await page.waitForLoadState("networkidle");await page.reload();await resume(page);await allRatings(page);await q(2).waitFor();
   await key('z');await enabled(page,'답 보기');await key('z');await q(1).waitFor();await allRatings(page);
   await key('z');await enabled(page,'답 보기');
   assert.deepEqual(errors,[]);
 }finally{await browser.close();}
});

test('quiz timer: on by default, Tab pauses, question 0s reveals, answer 40s rates Again, switch off persists',async()=>{
 const browser=await chromium.launch({headless:true,channel:'chrome'});const context=await contextFor(browser,{timer:true,extraHTTPHeaders:{'X-Root-Test-User':'timer-user'}});
 await context.route('**/api/me',r=>r.fulfill({json:{id:'a',email:'a@example.com',isApproved:true,isAdmin: false, canManage: false}}));
 const page=await context.newPage(),errors=[],events=[];page.on('pageerror',e=>errors.push(e.message));
 await context.route('**/api/root-learning/sessions/*/events',route=>{events.push(route.request().postDataJSON());return route.continue();});
 await page.clock.install();
 try{
   await page.goto(url);await page.getByRole('button',{name:'오늘 학습 시작'}).click();await enabled(page,'답 보기');
   const left=page.getByRole('timer');const sw=page.getByRole('switch',{name:'타이머'});
   assert.equal(await sw.getAttribute('aria-checked'),'true');
   const first=Number((await left.textContent()).replace(/\D/g,''));assert.ok([20,30,40].includes(first),'question seconds by format');
   await page.keyboard.press('Tab');await page.clock.runFor(first*1000+5000);
   assert.match(await left.getAttribute('aria-label'),/^일시정지/);assert.equal(events.filter(e=>e.kind==='reveal').length,0,'paused timer never reveals');
   await page.keyboard.press('Tab');await page.clock.runFor(first*1000+500);
   await allRatings(page);const reveal=events.find(e=>e.kind==='reveal');assert.equal(reveal.attempted,true);
   assert.match(await left.textContent(),/^40초$/);await screenshot(page,'quiz-timer-answer');
   await page.clock.runFor(40500);await page.waitForFunction(()=>!document.querySelector('.quiz-grade'));
   const rate=events.find(e=>e.kind==='rate');assert.equal(rate.selfRating,'Again');
   await enabled(page,'답 보기');
   await sw.click();assert.equal(await sw.getAttribute('aria-checked'),'false');assert.equal(await left.count(),0);
   assert.equal(await page.evaluate(()=>localStorage.getItem('studyez:quiz-timer')),'off');
   await page.clock.runFor(60000);assert.equal(events.filter(e=>e.kind==='reveal').length,1,'switched-off timer never reveals');
   await page.reload();await resume(page);assert.equal(await page.getByRole('switch',{name:'타이머'}).getAttribute('aria-checked'),'false');
   assert.deepEqual(errors,[]);
 }finally{await browser.close();}
});
