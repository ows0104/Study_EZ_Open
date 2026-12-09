import { useEffect, useRef, useState } from 'react';
import { api } from '../api';
import './roots.css';
import { saveRootWebFile } from './rootWeb';
import { pollAfterSettled } from './pollChain';
import { RemakeConfirm } from '../calendar/panelShared';

type Input={conceptMap:string;points:string;scope:string;examDate:string|null;inputMode?:'provided'|'source'};
type Generation={id:string;requestId?:string;state:string;stage:string;message:string;published:boolean;revision:string;
  authoring?:string;parallelAuthoring?:boolean;pipeline?:string|null;awaitingWeb?:boolean;dispatched?:boolean;
  sources?:{id:string;kind:string;filename:string}[];operatorResumes?:number;restartOf?:string|null;notesOnly?:boolean;
  privatePilot:boolean;featureEnabled:boolean;input:Input;report?:{repairRounds:number;taskCount:number;targetCount:number;
    v6?:{authored:number;filled:number;tiers:Record<string,number>;choices:number;reviews:number;medicalReviewed:boolean;marked:boolean;
      skippedPrerequisites:number;stages:{name:string;status:string;attempt:number;error:string}[]};
    pipelineVersion?:string;addRounds?:number;fixCount?:number;notReady?:number;mergedDuplicates?:number;unplacedQuestions?:number;coverageFallback?:number;unplacedList?:{question_id:string;reason:string;question:string}[];importanceNotes?:number;
    flaggedList?:{question_id:string;tier:string;kind:string;note:string;question:string}[];uncheckedPlacements?:number;
    lastResortPlacements?:number;splits?:{question_id:string;parts:string[]}[];
    skippedAdditions?:{question_id:string;question:string;reason:string}[];fixRefusals?:{question_id:string;reason:string}[];
    reasonAdditions?:{question_id:string;tier:string;question:string}[];
    examPointAdditions?:{question_id:string;question:string}[];
    issues:string[];questionNotes:{source:string;question_id:string;verdict:string;note:string}[];
    coverage:{point_id:string;status:string;reason:string}[]}|null};
// compact: 강의 패널 「복습 퀴즈」 줄의 관리자 「만들기」 단추 하나(2026-12-08 사용자 「관리자 세션 그냥 없애고 … 복습 퀴즈도 마찬가지로」).
// 같은 날 「할 수 있으면 활성화, 해야 하면 테두리에 색」(docs/changes/2026-12-08-make-left-stale):
// 올해 필기가 있으면 「만들기」(색 실선) · 게시되면 「다시 만들기」(무색 점선, 이유·확인 뒤 공개판 교체) ·
// 멈추면 사정 한 줄과 「이어 만들기」(색 실선) · 자료가 바뀌면 「다시 만들기」에 색. 「족보 빼고」는 Main-Quiz 화면에만.
type Props={subject:string;runId:string;onPublished?:()=>void;compact?:boolean};
// The click is this lecture's approval to send its sources to Codex CLI and, once validated, to publish (2026-11-09).
// 2026-11-11 사용자 「예습퀴즈처럼 다 빼고 버튼 하나만 남겨줘. 선택지는 지금 가장 최신 파이프라인으로. 기본 학생 공개.
// 체크하면 학생 비공개.」 (docs/changes/2026-11-11-main-quiz-one-button): a new request is always the newest pipeline,
// 새 구조 2 = map-tree/3 (root-generation/4) from the lecture's own sources on CLI. The one checkbox is privatePilot.
// A resume still repeats its original request exactly, whatever pipeline it used.
// 2026-12-08 사용자 「복습 퀴즈 만들기(학생공개, v6로 기본값. 따라서 체크 박스 없애기)」(docs/changes/2026-12-08-admin-panel-tidy):
// 새 요청은 늘 v6(map-tree/6, root-generation/6)·학생 공개다. 공개 범위·v6 체크 박스와 승인 안내·생성 결과 블록은 뺐다.
const V6='map-tree/6';
const NEW_REQUEST={conceptMap:'',points:'',scope:'',examDate:null,inputMode:'source' as const,
  authoring:'cli' as const,parallelAuthoring:false,pipeline:V6};
// map-tree/4 (root-generation/5, docs/changes/2026-11-30-main-quiz-v5): a restart of a map-tree/4 request stays map-tree/4.
const LEAN='map-tree/4';
const MAP_TREES=['map-tree/1','map-tree/2','map-tree/3',LEAN,V6];
// 무엇이 바뀌었나(docs/changes/2026-12-09-remake-changed-materials): 공개판을 만든 자료와 지금 자료, 종류별.
type MaterialChange={kind:string;label:string;change:'added'|'removed'|'reuploaded'|'new-file';before:string[];after:string[];uploadedAt:string|null};
type Latest={generation:Generation|null;materialsReady?:boolean;materialsChanged?:boolean;materialsChanges?:MaterialChange[]};
const CHANGE_WORDS={added:'새로 붙음',removed:'빠짐',reuploaded:'다시 올림','new-file':'새 파일'};
function shortTime(iso:string|null){
  if(!iso)return '';const d=new Date(iso);if(Number.isNaN(d.getTime()))return '';
  return `${d.getMonth()+1}/${d.getDate()} ${String(d.getHours()).padStart(2,'0')}:${String(d.getMinutes()).padStart(2,'0')}`;
}
/** 한 줄: 「바뀐 자료: 올해 필기 새 파일 12/8 13:11 · 족보 다시 올림 12/8 15:23」. 좁은 패널에서는 항목 사이에서만 꺾이게
 *  항목 안의 띄어쓰기는 줄바꿈 없는 공백이다. */
function changesLine(changes:MaterialChange[]){
  const item=(c:MaterialChange)=>[c.label,CHANGE_WORDS[c.change]??c.change,shortTime(c.uploadedAt)].filter(Boolean).join(' ').replace(/ /g,' ');
  return changes.length?'바뀐 자료: '+changes.map(item).join(' · '):'';
}
/** title: 종류마다 「이전 → 지금」 파일명. */
function changesDetail(changes:MaterialChange[]){
  return changes.map(c=>`${c.label}: ${c.before.join(', ')||'(없음)'} → ${c.after.join(', ')||'(없음)'}`).join('\n');
}
export function RootGenerationPanel(props:Props) {
  return <GenerationPanel key={props.subject+'/'+props.runId} {...props}/>;
}
function GenerationPanel({subject,runId,onPublished,compact=false}:Props) {
  const base=`/api/admin/root-learning/lectures/${encodeURIComponent(subject)}/${encodeURIComponent(runId)}/generation`;
  // 「족보 빼고 출제」(docs/changes/2026-12-04-main-quiz-notes-only): v6 요청에서만. 등록된 족보는 그대로 두고 올해 필기만 보낸다.
  const [notesOnly,setNotesOnly]=useState(false);
  const [reason,setReason]=useState('');
  const [job,setJob]=useState<Generation|null>(null);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  const [loaded,setLoaded]=useState(false);
  const sending=useRef(false);
  const [loadVersion,setLoadVersion]=useState(0);
  // 서버가 같이 주는 두 값(2026-12-08-make-left-stale): 올해 필기가 등록됐나 · 공개판을 만든 자료가 지금 것과 다른가.
  const [ready,setReady]=useState(false);
  const [changed,setChanged]=useState(false);
  const [changes,setChanges]=useState<MaterialChange[]>([]);
  const [askingRemake,setAskingRemake]=useState(false);
  useEffect(()=>{let live=true;api<Latest>(base).then(({generation:g,materialsReady,materialsChanged,materialsChanges})=>{
    if(live){setLoaded(true);if(g)setJob(g);setReady(!!materialsReady);setChanged(!!materialsChanged);setChanges(materialsChanges??[]);}
  }).catch(e=>{if(live)setError(e.message);});return()=>{live=false;};},[base,loadVersion]);
  const pending=!!job&&(['queued','running'].includes(job.state)||!!job.awaitingWeb&&!['canceled','failed'].includes(job.state));
  useEffect(()=>{
    if(!pending)return;
    let live=true;
    // 고정 간격은 이 GET이 3초보다 오래 걸릴 때 요청을 겹쳐 쌓는다 — 까닭은 pollChain.ts에 있다.
    const stop=pollAfterSettled(()=>api<Latest>(base).then(({generation:g,materialsReady,materialsChanged,materialsChanges})=>{
      if(live){setJob(g);setReady(!!materialsReady);setChanged(!!materialsChanged);setChanges(materialsChanges??[]);if(g?.published)onPublished?.();}
    }).catch(e=>{if(live)setError(e.message);}),3000);
    return()=>{live=false;stop();};
  },[base,pending,onPublished]);
  // mode: 'new' (the newest default), 'resume' (the original request, remaining budgets) or 'restart' (「새로 출제」:
  // the newest default as a new request beside the ended one, fresh budgets; docs/changes/2026-11-11-main-quiz-start-over).
  async function send(mode:'new'|'resume'|'restart'|'replace'='new'){
    if(sending.current)return;
    sending.current=true;setBusy(true);setError('');
    try{
      // A resume repeats the original request exactly (the server refuses a changed input under the same ID).
      const original=mode==='resume'&&job?job:null;
      let body;
      if(original){
        const source=(original.input.inputMode??'provided')==='source';
        body={...original.input,conceptMap:source?'':original.input.conceptMap,points:source?'':original.input.points,
          inputMode:source?'source':'provided',requestId:original.requestId??crypto.randomUUID(),privatePilot:original.privatePilot,resume:true,
          authoring:original.authoring??'cli',parallelAuthoring:original.parallelAuthoring??false,
          ...(original.pipeline?{pipeline:original.pipeline}:{}),...(reason.trim()?{resumeReason:reason.trim()}:{})};
      }else if(mode==='restart'&&job)body={...NEW_REQUEST,...(job.pipeline===LEAN?{pipeline:LEAN}:job.notesOnly?{notesOnly:true}:{}),requestId:crypto.randomUUID(),privatePilot:job.privatePilot,resume:false,
        restart:true,resumeReason:reason.trim()};
      // 게시된 판의 「다시 만들기」: 서버의 공개판 교체(restart+replacePublished). 새 판은 늘 v6·학생 공개, 족보 빼고 만든 판이면 그대로.
      else if(mode==='replace'&&job)body={...NEW_REQUEST,...(job.notesOnly?{notesOnly:true}:{}),requestId:crypto.randomUUID(),privatePilot:false,resume:false,
        restart:true,replacePublished:true,resumeReason:reason.trim()};
      else body={...NEW_REQUEST,...(notesOnly?{notesOnly:true}:{}),requestId:crypto.randomUUID(),privatePilot:false,resume:false};
      const result=await api<{generation:Generation}>(base,{method:'POST',body:JSON.stringify(body)});
      setJob(result.generation);setReason('');setAskingRemake(false);if(result.generation.published)onPublished?.();
    }catch(e){setError(e instanceof Error?e.message:'요청을 저장하지 못했습니다.');}finally{sending.current=false;setBusy(false);}
  }
  const resumable=!!job&&!job.published&&!pending&&!job.awaitingWeb;
  const needsReason=resumable&&MAP_TREES.includes(job?.pipeline??'');
  // The server sets aside only an ended request (failed·canceled); a held one is resumed or stopped first.
  const restartable=needsReason&&['failed','canceled'].includes(job?.state??'');
  const fresh=!resumable&&!pending;
  // 학생 공개로 게시된 판이 있으면 서버가 새 요청을 거절한다 — 단추를 미리 잠근다. 비공개 시범 판 뒤에는 새로 요청할 수 있다.
  const published=!!job?.published&&!job.privatePilot;
  const label=busy?'요청 중…':published?'게시됨':job?.state==='queued'&&pending?'러너 대기':pending?'만드는 중…':resumable?'이어서 만들기':'만들기';
  if(compact){
    if(!loaded)return <button type="button" className="step-make is-review" disabled={!error}
      onClick={()=>{setError('');setLoadVersion(v=>v+1);}}>{error?'다시 확인':'확인 중…'}</button>;
    if(published){
      // 만들어졌다: 「다시 만들기」. 해도 되고 안 해도 되니 무색 점선, 자료가 바뀌었으면 색과 무엇이 바뀌었는지 한 줄.
      const line=changed?changesLine(changes):'';
      return <>
        <button type="button" className={`step-make is-review${changed?' is-stale':''}`} disabled={busy}
          title={changed?`자료가 바뀌었습니다 — 복습 퀴즈 다시 만들기 (관리자)${changes.length?'\n'+changesDetail(changes):''}`:'복습 퀴즈 다시 만들기 · v6 · 학생 공개 (관리자)'}
          onClick={()=>setAskingRemake(true)}>{busy?'요청 중…':'다시 만들기'}</button>
        {line&&<p className="step-make-note" title={changesDetail(changes)}>{line}</p>}
        {askingRemake&&<input className="step-make-reason" aria-label="다시 만들기 이유" placeholder="다시 만드는 이유" value={reason} maxLength={500} onChange={e=>setReason(e.target.value)}/>}
        {askingRemake&&<RemakeConfirm confirm="다시 만들기"
          message={reason.trim()?'학생에게 보이는 복습 퀴즈가 새 판으로 바뀝니다. 지금 판의 학습 기록은 새 판에 이어지지 않을 수 있습니다.':'위 칸에 다시 만드는 이유를 적으세요.'}
          onConfirm={()=>{if(reason.trim())void send('replace');}} onCancel={()=>{setAskingRemake(false);setReason('');}}/>}
        {error&&<p className="step-make-note is-error" role="alert">{error}</p>}
      </>;
    }
    // 멈췄다: 사정 한 줄을 보이고 「이어 만들기」(해야 하니 색). 처음: 올해 필기가 있어야 「만들기」가 열린다(색).
    const stopped=resumable&&!!job;
    const short=busy?'요청 중…':job?.state==='queued'&&pending?'러너 대기':pending?'만드는 중…':stopped?'이어 만들기':'만들기';
    const log=stopped?job.message||job.stage||`멈춤 (${job.state})`:'';
    return <>
      <button type="button" className={`step-make is-review${pending?'':' is-new'}`}
        title={pending?job?.stage||job?.message||'복습 퀴즈 만드는 중':stopped?log:ready?'복습 퀴즈 만들기 · v6 · 학생 공개 (관리자)':'올해 필기가 아직 없습니다'}
        disabled={busy||pending||!stopped&&!ready||needsReason&&!reason.trim()}
        onClick={()=>void send(stopped?'resume':'new')}>{short}</button>
      {restartable&&<button type="button" className="step-make is-review" disabled={busy||!reason.trim()} onClick={()=>void send('restart')}>새로 출제</button>}
      {log&&<p className="step-make-note">{log}</p>}
      {needsReason&&<input className="step-make-reason" aria-label="이어 하기 이유" placeholder="이어 하기·새로 출제 이유" value={reason} maxLength={500} onChange={e=>setReason(e.target.value)}/>}
      {error&&<p className="step-make-note is-error" role="alert">{error}</p>}
    </>;
  }
  return <section className="root-card root-generation" aria-label="복습 퀴즈 만들기"><h3>복습 퀴즈 만들기</h3>
    {needsReason&&<label>이유 (이어 하기·새로 출제 모두 이유가 있을 때만 다시 돕니다)<input aria-label="이어 하기 이유" value={reason} maxLength={500} onChange={e=>setReason(e.target.value)}/></label>}
    <div className="root-generation-action">
      <button className="is-primary" title={job&&!published?job.stage||job.message:undefined}
        disabled={!loaded&&!error||busy||pending||published||needsReason&&!reason.trim()}
        onClick={()=>{if(!loaded){setError('');setLoadVersion(v=>v+1);}else void send(resumable?'resume':'new');}}>{loaded?label:error?'기존 작업 다시 확인':'기존 작업 확인 중…'}</button>
      {restartable&&<button disabled={busy||!reason.trim()} onClick={()=>void send('restart')}>새로 출제 (처음부터)</button>}
      {fresh&&!published&&<label><input type="checkbox" checked={notesOnly} disabled={busy} onChange={e=>setNotesOnly(e.target.checked)}/>족보 빼고 (올해 필기만)</label>}
    </div>
    {published&&changed&&changes.length>0&&<p title={changesDetail(changes)}>{changesLine(changes)}</p>}
    {error&&<p role="alert">{error}</p>}
    {job?.awaitingWeb&&<details><summary>응답 전달 복구</summary><p>자동 회수가 되지 않을 때만 완성된 응답 파일을 전달하세요.</p><label>완성된 웹 응답 JSON 불러오기 (기존 MD 지원)<input type="file" accept=".json,.md" aria-label="웹 응답 파일" disabled={busy} onChange={async e=>{const file=e.target.files?.[0];if(!file)return;setBusy(true);try{await saveRootWebFile(job.id,file);setError('');}catch(err){setError((err as Error).message);}finally{setBusy(false);}}}/></label></details>}
  </section>;
}
