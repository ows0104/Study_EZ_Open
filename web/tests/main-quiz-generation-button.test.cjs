const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');const path=require('node:path');const vm=require('node:vm');
const ts=require('typescript');const jsx=require('react/jsx-runtime');
const code=ts.transpileModule(fs.readFileSync(path.join(__dirname,'../src/bank/RootGenerationPanel.tsx'),'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,jsx:ts.JsxEmit.ReactJSX}}).outputText;
const tick=()=>new Promise(resolve=>setImmediate(resolve));
function fixture(job=null,{compatible=true,loadFails=false,compact=false,ready=true,changed=false,changes=undefined}={}){
  let cursor=0;const slots=[],effects=[],calls=[],sent=[],published=[];let loadingFails=loadFails;
  const hooks={
    useState(initial){const i=cursor++;if(!(i in slots))slots[i]=initial;return [slots[i],value=>slots[i]=typeof value==='function'?value(slots[i]):value];},
    useRef(initial){const i=cursor++;return slots[i]??(slots[i]={current:initial});},
    useEffect(fn,deps){const i=cursor++;if(!slots[i]||deps.some((d,k)=>d!==slots[i][k])){slots[i]=deps;effects.push(fn);}}
  };
  const exports={};vm.runInNewContext(code,{exports,setInterval:()=>1,clearInterval(){},crypto:require('node:crypto').webcrypto,require:id=>{
    if(id==='react')return hooks;if(id==='react/jsx-runtime')return jsx;
    if(id==='react-router-dom')return {Link:'a'};if(id.endsWith('.css'))return {};
    if(id==='../bridge/previewBridge')return {extensionCompatible:()=>compatible,extensionInputMinimum:()=>''};
    if(id==='../calendar/panelShared')return {RemakeConfirm:'RemakeConfirm'};
    if(id==='./pollChain')return {pollAfterSettled:()=>()=>{}};
    if(id==='./rootWeb')return {sendRootWeb:async id=>sent.push(id),saveRootWebFile:async()=>{}};
    if(id==='../api')return {api:async(url,init)=>{calls.push({url,init});if(!init){if(loadingFails)throw Error('조회 실패');return {generation:job,materialsReady:ready,materialsChanged:changed,materialsChanges:changes};}return {generation:{...job,id:'new',state:'queued',awaitingWeb:false,published:false}};}};
    throw Error(id);
  }});
  function render(){cursor=0;const child=exports.RootGenerationPanel({subject:'test',runId:'demo',onPublished:()=>published.push(true),compact});const tree=child.type(child.props);while(effects.length)effects.shift()();return tree;}
  function nodes(tree,type){if(!tree||typeof tree!=='object')return [];if(Array.isArray(tree))return tree.flatMap(x=>nodes(x,type));return [...(tree.type===type?[tree]:[]),...nodes(tree.props?.children,type)];}
  return {render,nodes,calls,sent,published,allowLoad(){loadingFails=false;},button(tree){return nodes(tree,'button')[0];}};
}
test('one button requests v6 (map-tree/6), opened to students, with no scope/v6 checkbox or approval note (2026-12-08)',async()=>{
  const f=fixture();assert.equal(f.button(f.render()).props.disabled,true);await tick();
  const tree=f.render();const b=f.button(tree);assert.equal(b.props.children,'만들기');assert.equal(b.props.disabled,false);
  assert.equal(f.nodes(tree,'button').length,1);
  // 남는 체크 박스는 「족보 빼고」 하나다. 공개 범위·v6 체크 박스는 없다.
  const inputs=f.nodes(tree,'input');assert.equal(inputs.length,1);assert.equal(inputs[0].props.type,'checkbox');assert.equal(inputs[0].props.checked,false);
  assert.match(JSON.stringify(tree),/족보 빼고/);assert.doesNotMatch(JSON.stringify(tree),/비공개|v6로 출제|이 강의의 승인|호출 상한/);
  assert.equal(f.nodes(tree,'textarea').length,0);assert.equal(f.nodes(tree,'details').length,0);
  assert.equal(f.nodes(tree,'div').some(n=>n.props.role==='note'),false);
  b.props.onClick();b.props.onClick();await tick();
  const writes=f.calls.filter(c=>c.init);assert.equal(writes.length,1);
  const payload=JSON.parse(writes[0].init.body);
  assert.deepEqual({...payload,requestId:undefined},{conceptMap:'',points:'',scope:'',examDate:null,inputMode:'source',authoring:'cli',parallelAuthoring:false,pipeline:'map-tree/6',privatePilot:false,resume:false,requestId:undefined});
  assert.equal(typeof payload.requestId,'string');assert.deepEqual(f.sent,[]);
  assert.equal(f.button(f.render()).props.disabled,true);
});
test('the one checkbox sends this lecture without its jokbo (notesOnly), still v6 and public',async()=>{
  const f=fixture();f.render();await tick();
  f.nodes(f.render(),'input')[0].props.onChange({target:{checked:true}});
  const tree=f.render();assert.equal(f.nodes(tree,'input')[0].props.checked,true);
  f.button(tree).props.onClick();await tick();
  const payload=JSON.parse(f.calls.find(c=>c.init).init.body);assert.equal(payload.notesOnly,true);assert.equal(payload.privatePilot,false);assert.equal(payload.pipeline,'map-tree/6');
});
test('a lecture already published to students cannot be requested again; the button says so',async()=>{
  const f=fixture({id:'pub',state:'done',published:true,authoring:'cli',pipeline:'map-tree/6',privatePilot:false,input:{conceptMap:'',points:'',scope:'',examDate:null,inputMode:'source'}});
  f.render();await tick();const tree=f.render();const b=f.button(tree);assert.equal(b.props.children,'게시됨');assert.equal(b.props.disabled,true);
  assert.equal(f.nodes(tree,'input').length,0);assert.doesNotMatch(JSON.stringify(tree),/게시 완료|생성·검수 결과|보낸 자료/);
});
test('a new request after an older private, supplied-map, parallel version is the newest default, public',async()=>{
  const f=fixture({id:'published',state:'done',published:true,authoring:'web',privatePilot:true,parallelAuthoring:true,input:{conceptMap:'Existing map',points:'Existing points',scope:'old scope',examDate:'2026-12-01',inputMode:'provided'}},{compatible:false});
  f.render();await tick();const tree=f.render();assert.equal(f.nodes(tree,'input')[0].props.checked,false);
  f.button(tree).props.onClick();await tick();
  const payload=JSON.parse(f.calls.find(c=>c.init).init.body);
  assert.equal(payload.pipeline,'map-tree/6');assert.equal(payload.inputMode,'source');assert.equal(payload.conceptMap,'');assert.equal(payload.scope,'');assert.equal(payload.examDate,null);
  assert.equal(payload.authoring,'cli');assert.equal(payload.parallelAuthoring,false);assert.equal(payload.privatePilot,false);assert.deepEqual(f.sent,[]);
});
test('failed generation resumes its request, authoring and budget without another web dispatch',async()=>{
  const f=fixture({id:'old',requestId:'original',state:'failed',authoring:'web',privatePilot:true,input:{conceptMap:'',points:'',scope:'original scope',examDate:null,inputMode:'source'}});
  f.render();await tick();const tree=f.render();const b=f.button(tree);assert.equal(b.props.children,'이어서 만들기');
  assert.equal(f.nodes(tree,'input').length,0);b.props.onClick();await tick();
  const payload=JSON.parse(f.calls.find(c=>c.init).init.body);assert.equal(payload.requestId,'original');assert.equal(payload.resume,true);assert.equal(payload.scope,'original scope');assert.deepEqual(f.sent,[]);
  assert.equal(payload.privatePilot,true);assert.equal(payload.pipeline,undefined);assert.equal(payload.authoring,'web');assert.equal(payload.parallelAuthoring,false);  // the original request, unchanged
});
test('a failed map-tree request resumes only with the administrator reason',async()=>{
  const f=fixture({id:'old',requestId:'mt',state:'failed',authoring:'cli',pipeline:'map-tree/1',parallelAuthoring:false,privatePilot:false,input:{conceptMap:'',points:'',scope:'',examDate:null,inputMode:'source'}});
  f.render();await tick();let tree=f.render();let b=f.button(tree);assert.equal(b.props.children,'이어서 만들기');assert.equal(b.props.disabled,true);
  const field=f.nodes(tree,'input').find(n=>n.props['aria-label']==='이어 하기 이유');field.props.onChange({target:{value:'runner laptop slept'}});
  tree=f.render();b=f.button(tree);assert.equal(b.props.disabled,false);b.props.onClick();await tick();
  const payload=JSON.parse(f.calls.find(c=>c.init).init.body);
  assert.equal(payload.requestId,'mt');assert.equal(payload.resume,true);assert.equal(payload.pipeline,'map-tree/1');assert.equal(payload.resumeReason,'runner laptop slept');assert.equal(payload.privatePilot,false);
});
test('a failed map-tree/2 request also needs the administrator reason',async()=>{
  const f=fixture({id:'old',requestId:'v3',state:'failed',authoring:'cli',pipeline:'map-tree/2',parallelAuthoring:false,privatePilot:true,input:{conceptMap:'',points:'',scope:'',examDate:null,inputMode:'source'}});
  f.render();await tick();const b=f.button(f.render());assert.equal(b.props.children,'이어서 만들기');assert.equal(b.props.disabled,true);
});
test('a failed map-tree request can start over: v6 default, same scope, fresh request, reason required',async()=>{
  const f=fixture({id:'old',requestId:'mt',state:'failed',authoring:'cli',pipeline:'map-tree/3',parallelAuthoring:false,privatePilot:true,input:{conceptMap:'',points:'',scope:'',examDate:null,inputMode:'source'}});
  f.render();await tick();let tree=f.render();
  let restart=f.nodes(tree,'button').find(b=>b.props.children==='새로 출제 (처음부터)');assert.ok(restart);assert.equal(restart.props.disabled,true);
  assert.equal(f.nodes(tree,'button').length,2);assert.equal(f.nodes(tree,'input').filter(n=>n.props.type==='checkbox').length,0);
  f.nodes(tree,'input').find(n=>n.props['aria-label']==='이어 하기 이유').props.onChange({target:{value:'pipeline changed'}});
  tree=f.render();restart=f.nodes(tree,'button').find(b=>b.props.children==='새로 출제 (처음부터)');assert.equal(restart.props.disabled,false);
  restart.props.onClick();restart.props.onClick();await tick();
  const writes=f.calls.filter(c=>c.init);assert.equal(writes.length,1);
  const payload=JSON.parse(writes[0].init.body);assert.notEqual(payload.requestId,'mt');assert.equal(typeof payload.requestId,'string');
  assert.deepEqual({...payload,requestId:undefined},{conceptMap:'',points:'',scope:'',examDate:null,inputMode:'source',authoring:'cli',parallelAuthoring:false,pipeline:'map-tree/6',privatePilot:true,resume:false,restart:true,resumeReason:'pipeline changed',requestId:undefined});
});
test('a failed request from an older map-tree also offers starting over with the newest pipeline',async()=>{
  const f=fixture({id:'old',requestId:'v1',state:'failed',authoring:'cli',pipeline:'map-tree/1',parallelAuthoring:false,privatePilot:false,input:{conceptMap:'',points:'',scope:'',examDate:null,inputMode:'source'}});
  f.render();await tick();let tree=f.render();
  f.nodes(tree,'input').find(n=>n.props['aria-label']==='이어 하기 이유').props.onChange({target:{value:'x'}});
  f.nodes(f.render(),'button').find(b=>b.props.children==='새로 출제 (처음부터)').props.onClick();await tick();
  const payload=JSON.parse(f.calls.find(c=>c.init).init.body);assert.equal(payload.pipeline,'map-tree/6');assert.equal(payload.privatePilot,false);assert.equal(payload.restart,true);
});
test('no start-over for web or non-map-tree requests, running ones or published ones',async()=>{
  for(const job of [
    {id:'w',requestId:'w',state:'failed',authoring:'web',privatePilot:true,input:{conceptMap:'',points:'',scope:'',examDate:null,inputMode:'source'}},
    {id:'h',requestId:'h',state:'held',authoring:'cli',pipeline:'map-tree/3',privatePilot:false,input:{conceptMap:'',points:'',scope:'',examDate:null,inputMode:'source'}},
    {id:'r',requestId:'r',state:'running',authoring:'cli',pipeline:'map-tree/3',privatePilot:false,input:{conceptMap:'',points:'',scope:'',examDate:null,inputMode:'source'}},
    {id:'p',requestId:'p',state:'done',published:true,authoring:'cli',pipeline:'map-tree/3',privatePilot:false,input:{conceptMap:'',points:'',scope:'',examDate:null,inputMode:'source'}}]){
    const f=fixture(job);f.render();await tick();
    assert.equal(f.nodes(f.render(),'button').some(b=>b.props.children==='새로 출제 (처음부터)'),false,job.id);
  }
});
test('CLI source generation does not require a bridge',async()=>{
  const f=fixture(null,{compatible:false});f.render();await tick();f.button(f.render()).props.onClick();await tick();
  assert.equal(f.calls.filter(c=>c.init).length,1);assert.deepEqual(f.sent,[]);
});
test('failed initial lookup can be retried without creating a job',async()=>{
  const f=fixture(null,{loadFails:true});f.render();await tick();let b=f.button(f.render());assert.equal(b.props.children,'기존 작업 다시 확인');assert.equal(b.props.disabled,false);
  f.allowLoad();b.props.onClick();f.render();await tick();b=f.button(f.render());assert.equal(b.props.children,'만들기');assert.equal(b.props.disabled,false);assert.equal(f.calls.filter(c=>c.init).length,0);
});

test('queued and running jobs block new generation after refresh',async()=>{
  for(const state of ['queued','running']){
    const f=fixture({id:'existing',state,privatePilot:true,input:{conceptMap:'',points:'',scope:'',examDate:null,inputMode:'source'}});
    f.render();await tick();assert.equal(f.button(f.render()).props.disabled,true);assert.equal(f.calls.filter(c=>c.init).length,0);
  }
});

// 강의 패널 compact 단추(docs/changes/2026-12-08-make-left-stale): 할 수 있으면 열리고, 해야 하면 색(is-new·is-stale).
const SRC={conceptMap:'',points:'',scope:'',examDate:null,inputMode:'source'};
const PUB={id:'pub',requestId:'pub',state:'done',published:true,authoring:'cli',pipeline:'map-tree/6',privatePilot:false,input:SRC};
test('panel: a first 복습 퀴즈 opens only once this year’s notes are registered, in colour',async()=>{
  let f=fixture(null,{compact:true,ready:false});f.render();await tick();let b=f.button(f.render());
  assert.equal(b.props.children,'만들기');assert.equal(b.props.disabled,true);assert.match(b.props.className,/is-new/);assert.match(b.props.title,/올해 필기/);
  f=fixture(null,{compact:true});f.render();await tick();b=f.button(f.render());assert.equal(b.props.disabled,false);assert.match(b.props.className,/is-review.*is-new/);
  b.props.onClick();await tick();const payload=JSON.parse(f.calls.find(c=>c.init).init.body);
  assert.equal(payload.pipeline,'map-tree/6');assert.equal(payload.privatePilot,false);assert.equal(payload.restart,undefined);
});
test('panel: a published 복습 퀴즈 offers a dashed remake that replaces it after a reason and a confirm',async()=>{
  const f=fixture({...PUB,notesOnly:true},{compact:true});f.render();await tick();let tree=f.render();let b=f.button(tree);
  assert.equal(b.props.children,'다시 만들기');assert.equal(b.props.disabled,false);assert.doesNotMatch(b.props.className,/is-new|is-stale/);
  assert.equal(f.nodes(tree,'RemakeConfirm').length,0);b.props.onClick();tree=f.render();
  const confirm=f.nodes(tree,'RemakeConfirm')[0];assert.ok(confirm);confirm.props.onConfirm();await tick();
  assert.equal(f.calls.filter(c=>c.init).length,0);                                  // 이유 없이는 안 보낸다
  f.nodes(tree,'input').find(n=>n.props['aria-label']==='다시 만들기 이유').props.onChange({target:{value:'필기 v2'}});
  tree=f.render();assert.match(f.nodes(tree,'RemakeConfirm')[0].props.message,/학습 기록/);
  f.nodes(tree,'RemakeConfirm')[0].props.onConfirm();await tick();
  const payload=JSON.parse(f.calls.find(c=>c.init).init.body);
  assert.deepEqual({...payload,requestId:undefined},{conceptMap:'',points:'',scope:'',examDate:null,inputMode:'source',authoring:'cli',parallelAuthoring:false,pipeline:'map-tree/6',
    notesOnly:true,privatePilot:false,resume:false,restart:true,replacePublished:true,resumeReason:'필기 v2',requestId:undefined});
});
test('panel: the remake takes colour when the notes or jokbo changed after publishing',async()=>{
  const f=fixture(PUB,{compact:true,changed:true});f.render();await tick();const b=f.button(f.render());
  assert.equal(b.props.children,'다시 만들기');assert.match(b.props.className,/is-review.*is-stale/);assert.match(b.props.title,/바뀌었습니다/);
});
// 무엇이 바뀌었나(docs/changes/2026-12-09-remake-changed-materials): 색이 들 때만 한 줄, 파일명은 title에.
test('panel: a coloured remake says which material changed, and the files in its title',async()=>{
  const changes=[{kind:'notes_current',label:'올해 필기',change:'new-file',before:['n v1.pdf'],after:['n v2.pdf'],uploadedAt:'2026-12-08T04:11:00+00:00'},
    {kind:'jokbo',label:'족보',change:'reuploaded',before:['j.pdf'],after:['j.pdf'],uploadedAt:'2026-12-08T06:23:00+00:00'}];
  const f=fixture(PUB,{compact:true,changed:true,changes});f.render();await tick();const tree=f.render();
  const note=f.nodes(tree,'p').find(n=>n.props.className==='step-make-note');assert.ok(note);
  assert.doesNotMatch(note.props.children.replace(/ · /g,''),/ /);                    // 항목 안에서는 줄이 안 꺾인다
  assert.match(note.props.children.replace(/ /g,' '),/^바뀐 자료: 올해 필기 새 파일 12\/8 \d\d:11 · 족보 다시 올림 12\/8 \d\d:23$/);
  assert.equal(note.props.title,'올해 필기: n v1.pdf → n v2.pdf\n족보: j.pdf → j.pdf');
  assert.match(f.button(tree).props.title,/바뀌었습니다[^]*n v1\.pdf → n v2\.pdf/);
  const plain=fixture(PUB,{compact:true,changed:false,changes:[]});plain.render();await tick();
  assert.equal(plain.nodes(plain.render(),'p').length,0);                             // 안 바뀌었으면 줄이 없다
  const big=fixture(PUB,{changed:true,changes:[changes[1]]});big.render();await tick();
  assert.match(JSON.stringify(big.render()).replace(/\\u00a0| /g,' '),/바뀐 자료: 족보 다시 올림/);                // Main-Quiz 화면의 큰 패널에도
});
test('panel: a stopped build shows why and resumes, in colour',async()=>{
  const f=fixture({id:'old',requestId:'v6',state:'failed',stage:'',message:'선지 단계 실패: 시간 초과',authoring:'cli',pipeline:'map-tree/6',privatePilot:false,input:SRC},{compact:true});
  f.render();await tick();const tree=f.render();const b=f.button(tree);
  assert.equal(b.props.children,'이어 만들기');assert.match(b.props.className,/is-new/);assert.match(JSON.stringify(tree),/선지 단계 실패: 시간 초과/);
});
