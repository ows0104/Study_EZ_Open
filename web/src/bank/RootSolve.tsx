import { Fragment, lazy, Suspense, useEffect, useRef, useState, type ReactNode } from 'react';
import type { RootAction, RootView } from '../types/rootLearning';
import type { BankQuestion as BankQuestionData, BankRating, BankTier } from '../types/bank';
import { api } from '../api';
import { QuestionBody, AnswerBody, AnswerReviewItems, hasAnswerReview } from './BankQuestion';
import { PersonalQuestionDialog, type PersonalQuestionResult } from './PersonalQuestionDialog';
import { MemoBox, MineQuestionDialog, type MemoHandle, type MineMode } from './MineQuestionDialog';
import { solveShown, useSolveOrder, type SolveBlock } from './solveOrder';
import { RootSummaryPanel, cardLine } from './RootToday';
import { Icon } from '../shell/icons';
import { ANSWER_SECONDS, questionSeconds, useQuizTimer, useTimerOn } from './quizTimer';
import { mcqChoices, recallChoices, useQuizMode } from './quizMode';
import { Toggle } from '../Toggle';
import { RootOrder } from './RootOrder';
import { useLectureNameHidden } from './lectureNameHidden';
import { ariaKeys, keyToken, matchAction } from '../shortcuts/catalog';
import { Keys } from '../shortcuts/ShortcutDialog';
import { useOpenSettings } from '../settings/layer';
import { useShortcuts } from '../shortcuts/store';

/** 별표 자리(2026-12-09-star-bar-pc): 넓은 화면은 아래 막대(되돌리기와 Again 사이), 좁은 화면은 문제 카드 오른쪽 위. */
const STAR_IN_BAR='(min-width: 900px)';
function useStarInBar(){
  const [wide,setWide]=useState(()=>typeof matchMedia==='function'&&matchMedia(STAR_IN_BAR).matches);
  useEffect(()=>{const m=matchMedia(STAR_IN_BAR),f=()=>setWide(m.matches);f();m.addEventListener('change',f);return()=>m.removeEventListener('change',f);},[]);
  return wide;
}

const PdfSlides = lazy(() => import('./RootPdfSlides').then(m => ({default:m.RootPdfSlides})));
const JokboSlides = lazy(() => import('./RootPdfSlides').then(m => ({default:m.RootJokboSlides})));

/** 강의록·족보 근거. Quiz Bank처럼 족보가 핵심이면 족보를 먼저, 아니면 강의록 뒤에 참고 족보를 둔다. */
function AnswerSlides({answer}:{answer:NonNullable<NonNullable<RootView['task']>['answer']>}){
  const notes=answer.pdfSlides??[], exams=answer.jokboPdfSlides??[];
  const examFirst=exams.some(s=>s.primary);
  const exam=exams.length?<JokboSlides slides={exams}/>:null;
  if(!notes.length&&!exams.length&&!answer.slides.length)return <p className="bank-note">이 문항에 연결된 참고 슬라이드가 없습니다.</p>;
  return <Suspense fallback={<p role="status">참고 슬라이드를 준비하고 있습니다…</p>}>
    {examFirst&&exam}
    {!!notes.length&&<PdfSlides slides={notes} focusKnown={!!answer.slideFocusKnown} statusKnown={!!answer.evidenceStatus}/>}
    {!examFirst&&exam}
  </Suspense>;
}
/** 예전 화면이 브라우저에 보관한 선지 선택(`…:picks`)을 지운다. 다른 보관값(초안·선지 보기 기록)은 건드리지 않는다. */
function clearSavedPicks() {
  try {
    for (const k of Object.keys(localStorage)) if (k.startsWith('studyez:root-draft:') && k.endsWith(':picks')) localStorage.removeItem(k);
  } catch { /* 저장소를 못 쓰면 지울 것도 읽지 않는다. */ }
}
const RATINGS: BankRating[] = ['Again', 'Hard', 'Good', 'Easy'];
/** 평가 버튼의 단축키 행동(shortcuts/catalog.ts). RATINGS와 같은 순서다. */
const RATING_ACTIONS = ['review.again', 'review.hard', 'review.good', 'review.easy'];
const TIER_LABEL: Record<BankTier,string> = {Essential:'★ Must-Know', Core:'Core', Important:'Important', Optional:'Optional'};

export function RootSolve({view,title,hideableTitle,scope,disabled,advancing,onAction,onToday,onError,onMap,onExtra,doneTitle,editPath,onEdited,tierPath,onTier,mineBase,onMineChanged,onMemo}:{view:RootView;title?:string;scope:string;disabled:boolean;
  /** 모아풀기(2026-11-24): 우상단 「강의명 숨기기」 스위치를 그린다. */
  hideableTitle?:boolean;
  editPath?:(questionId:string)=>string;onEdited?:(result:PersonalQuestionResult)=>void;
  /** 내 문제·뒷면 메모(2026-11-15) API 기준 주소. 없으면 메뉴·메모를 그리지 않는다. */
  mineBase?:string;onMineChanged?:()=>void;onMemo?:(questionId:string,memo:string)=>void;
  /** 「내 중요도」 저장 경로(2026-11-09). 없으면 선택을 그리지 않는다. */
  tierPath?:(questionId:string)=>string;onTier?:(question:BankQuestionData)=>void;
  advancing:boolean;onAction:(a:RootAction)=>void;onToday:()=>void;onError:(message:string)=>void;onMap?:()=>void;
  /** 마침 화면의 「추가 학습」(2026-12-01-card-count-today-all)과 그 회차의 제목. 없으면 버튼이 없다. */
  onExtra?:()=>void;doneTitle?:string}) {
  const task=view.task;
  const key=`studyez:root-draft:${scope}:${JSON.stringify([view.revision,task?.id])}`;
  const [picked,setPicked]=useState<Set<string>>(new Set());
  // 순서 맞추기(2026-11-18 ordering-screen)에서 놓은 단계 ID, 놓은 차례대로.
  const [placed,setPlaced]=useState<string[]>([]);
  // 「폈음」은 그 문항의 것일 때만 참이다 — 다음 문항이 그려지는 첫 순간에 앞 문항의 값으로 선지가 비치지 않게 한다.
  // seen: 한 번이라도 폈는지. 다시 접어도(2026-11-12, V·Z) 도움받은 풀이 기록은 그대로 남는다.
  const [choiceState,setChoiceState]=useState({key:'',shown:false,seen:false});
  const choices=choiceState.key===key&&choiceState.shown;
  const choicesSeen=choiceState.key===key&&choiceState.seen;
  const setChoices=(shown:boolean,seen=shown)=>setChoiceState({key,shown,seen});
  const [imageState,setImageState]=useState<{taskId:string;ready:boolean}|null>(null);
  // 힌트(2026-11-15 photo-quiz-import): 발문에서 뺀 부위·염색·임상 단서. 펼친 문항의 key만 기억한다(다음 문항은 접힌 채).
  const [clueKey,setClueKey]=useState('');
  const clue=task?.question.clue??'';
  const clueOpen=!!clue&&clueKey===key;
  function toggleClue(){setClueKey(clueOpen?'':key);heading.current?.focus({preventScroll:true});}
  const [editing,setEditing]=useState(false);
  const [editNote,setEditNote]=useState('');
  // 내 문제 창(2026-11-15)과 메모 입력: 열려 있는 동안 타이머를 멈춘다(해설 40초가 쓰는 중에 Again을 누르지 않게).
  const [mineMode,setMineMode]=useState<MineMode|null>(null);
  const [memoEditing,setMemoEditing]=useState(false);
  // 카드 칸의 차례·보임(설정 「순서」, solveOrder.ts)과 M으로 여는 메모 입력(2026-12-09-quiz-memo).
  const solve=useSolveOrder();
  const memoBox=useRef<MemoHandle>(null);
  // 단축키 지정 창(2026-12-03 custom-shortcuts): 열려 있는 동안 타이머를 멈춘다.
  const openSettings=useOpenSettings();
  const {bindings}=useShortcuts();
  const mineQuestion=!!task?.question.personalAdded;
  const mineTools=!!(mineBase&&view.mineEnabled&&task);
  const [tierBusy,setTierBusy]=useState(false);
  const heading=useRef<HTMLHeadingElement>(null);
  const menu=useRef<HTMLDetailsElement>(null);
  const locked=disabled||advancing||!!view.blocked;
  const imagesReady=!task?.question.stimuli?.length||(imageState?.taskId===task.id&&imageState.ready);
  // 객관식 모드(2026-11-14): 선지가 있는 모든 문항을 처음부터 선지로 푼다. 정답 개수는 알리지 않고 여러 개를 고를 수 있다.
  const [mode,setMode]=useQuizMode();
  // 순서형 나열(2026-11-18 ordering-screen)은 선지 대신 순서 맞추기. 객관식 모드는 처음부터, 주관식은 V로 편다.
  const orderItems=task?.question.order_items?.length?task.question.order_items:null;
  // 순서대로 고르기(2026-12-10 ordered-pick): 자리 이름이 있으면 오답이 섞인 선지에서 자리마다 하나씩 고른다.
  const orderSlots=orderItems&&task?.question.order_slots?.length?task.question.order_slots:null;
  const mcq=mode==='mcq'&&task&&!orderItems?mcqChoices(task.question,task.answer):null;
  const hiddenChoices=!mcq&&!orderItems&&task?.question.mcq_mode==='recall_first'&&!choices&&!task.answer;
  // 「선지 보기」(2026-11-12): 문항의 options와 별개인 선지. 사용자가 펼 때만 보이고, 편 풀이는 도움받은 풀이로 남는다.
  // 2026-11-14 choices-merge부터 객관식 모드와 같은 선지(mcq_choices)를 먼저 쓴다 — 빈칸·순서 문항도 편다.
  const recallSet=!mcq&&!orderItems&&task?recallChoices(task.question,task.answer):null;
  const recall=recallSet?.choices??null;
  const orderRecall=!!orderItems&&mode!=='mcq';
  const recallClosed=(!!recall||orderRecall)&&!choices&&!task?.answer;
  const recallOpen=(!!recall||orderRecall)&&choices&&!task?.answer;
  const orderShown=!!orderItems&&(mode==='mcq'||choices||!!task?.answer&&choicesSeen);
  useEffect(()=>{
    // 고른 선지는 문항을 열 때마다 비운다(사용자 2026-11-14 「무조건 과거 기록은 삭제되도록」). 예전에 보관한 선택도 지운다.
    setPicked(new Set());setPlaced([]);clearSavedPicks();
    try {
      const saved=localStorage.getItem(key+':choices');
      setChoices(saved==='shown',saved==='shown'||saved==='seen');
    }catch{setChoices(false);onError('보관된 선지 보기 기록을 읽지 못했습니다. 원본을 보존했습니다.');}
    menu.current?.removeAttribute('open');setEditing(false);setEditNote('');setMineMode(null);setMemoEditing(false);
    heading.current?.focus();window.scrollTo(0,0);
  },[key]);
  function save(suffix:string,text:string) {
    try{localStorage.setItem(key+suffix,text);return true;}
    catch{onError('선지 선택을 보관하지 못했습니다. 브라우저 저장 공간을 확인하세요.');return false;}
  }
  function pick(id:string){
    if(locked||task?.answer)return;
    // 나눠 묻는 문항은 묶음마다 하나를 고른다(같은 묶음의 다른 선택을 비운다).
    const group=(mcq??recallSet)?.groups?.find(g=>g.ids.includes(id));
    // 펴 본 선지는 나열만 여럿을 고른다(단답·빈칸·순서는 정답 선지가 하나).
    const single=!group&&!mcq&&(task?.question.format==='mcq'||(!!recall&&task?.question.format!=='list'));
    const next=new Set(single?[]:[...picked].filter(other=>!group||other===id||!group.ids.includes(other)));
    if(picked.has(id)&&!single)next.delete(id);else next.add(id);
    setPicked(next);
    heading.current?.focus({preventScroll:true});
  }
  /** 순서 맞추기: 안 놓은 단계는 끝에 놓고, 놓은 단계는 그것만 뺀다. */
  function place(id:string){
    if(locked||task?.answer)return;
    setPlaced(now=>now.includes(id)?now.filter(other=>other!==id):orderSlots&&now.length>=orderSlots.length?now:[...now,id]);
    heading.current?.focus({preventScroll:true});
  }
  function showChoices(){if(save(':choices','shown'))setChoices(true);heading.current?.focus({preventScroll:true});}
  /** 편 단답·나열 선지를 다시 접는다(V 한 번 더·Z·Ctrl+Z). 안 보이는 선택이 답으로 가지 않게 고른 것도 비운다. */
  function hideChoices(){
    if(save(':choices','seen')){setChoices(false,true);setPicked(new Set());setPlaced([]);}
    heading.current?.focus({preventScroll:true});
  }
  function reveal(attempted=true){
    if(locked||!task||task.answer||attempted&&!imagesReady)return;
    // Retired text drafts remain untouched in storage; no new text is required.
    const response=orderShown&&placed.length?`순서: ${placed.join(' → ')}`:picked.size?`선택: ${[...picked].join(', ')}`:'';
    onAction({kind:'reveal',attempted,response,helped:view.mapSeen,
      // 객관식 모드의 풀이는 주관식과 같은 풀이로 기록·평가한다(사용자 2026-11-14 「분리하지 말고」). 덧붙인 선지(객관식 모드·OX·선지 보기)는
      // 도움받은 풀이로 세지 않고, 문항 자체 선지는 주관식 모드와 같게 센다.
      choicesShown:mcq||orderItems&&mode==='mcq'?!!task.question.options.length:recall||orderItems?choicesSeen:!!task.question.options.length&&!hiddenChoices,
      ...(attempted&&task.question.stimuli?.length?{stimulusHashes:task.question.stimuli.map(s=>s.sha256)}:{})});
    heading.current?.focus({preventScroll:true});
  }
  /** 내 계정·이 판의 이 문항에만 적용. 바꾼 중요도는 그 문항 복습 간격에만 반영된다(서버 state.replay). */
  async function changeTier(tier:BankTier|null){
    if(!task||!tierPath||tierBusy)return;
    setTierBusy(true);setEditNote('');
    try{
      const got=await api<{question:BankQuestionData;rescheduled:boolean}>(tierPath(task.question.question_id),
        {method:'PUT',body:JSON.stringify({requestId:crypto.randomUUID(),tier})});
      onTier?.(got.question);
      setEditNote((got.question.personalTier?`내 중요도를 ${TIER_LABEL[got.question.tier]}로 저장했습니다.`:'원래 중요도로 되돌렸습니다.')
        +(got.rescheduled?' 이 문항의 복습 예정일을 다시 계산했습니다.':''));
    }catch(cause){onError((cause as Error).message);}
    finally{setTierBusy(false);}
  }
  /** 내 문제 지우기(2026-11-15). 계획·풀이에서 빠지고 기록은 남는다. */
  async function removeMine(){
    if(!task||!mineBase||!window.confirm('이 내 문제를 지울까요? 앞으로 나오지 않습니다. 지금까지의 기록은 남습니다.'))return;
    try{
      await api(`${mineBase}/mine/${encodeURIComponent(task.question.question_id)}`,{method:'PUT',body:JSON.stringify({requestId:crypto.randomUUID(),action:'delete'})});
      setEditNote('내 문제를 지웠습니다.');onMineChanged?.();
    }catch(cause){onError((cause as Error).message);}
  }
  // 별표(2026-12-08-mq-star): 답 전·후 모두 `(기본, 설정에서 바꿈)나 아래 단추로. 서버 값(task.starred) 위에 이 화면에서 바꾼 것을 덮는다 —
  // 미리 받은 다음 문항·되돌리기 화면이 옛 값을 들고 있어도 방금 바꾼 별표가 보이게. 옛 서버(starred 없음)·내 문제에는 그리지 않는다.
  const [starOverride,setStarOverride]=useState<Record<string,boolean>>({});
  const starQueue=useRef<Promise<unknown>>(Promise.resolve());
  const starShown=!!(mineBase&&task&&task.starred!==undefined&&!mineQuestion);
  const starInBar=useStarInBar();
  const starred=!!task&&(starOverride[task.question.question_id]??!!task.starred);
  function toggleStar(){
    if(!task||!mineBase||!starShown)return;
    const qid=task.question.question_id,next=!starred;
    setStarOverride(prev=>({...prev,[qid]:next}));
    starQueue.current=starQueue.current.then(()=>api(`${mineBase}/questions/${encodeURIComponent(qid)}/star`,
      {method:'PUT',body:JSON.stringify({requestId:crypto.randomUUID(),starred:next})}))
      .catch((cause:unknown)=>{setStarOverride(prev=>({...prev,[qid]:!next}));onError(`별표를 저장하지 못했습니다. ${(cause as Error).message}`);});
    heading.current?.focus({preventScroll:true});
  }
  const starButton=(className:string)=><button type="button" className={`${className}${starred?' is-on':''}`} aria-pressed={starred} disabled={disabled}
    title={starred?'별표 떼기':'별표 — 별표한 문제는 오답노트 퀴즈 탭에 보입니다'} onClick={toggleStar}
    aria-keyshortcuts={ariaKeys(bindings['review.star'])}><span aria-hidden="true">{starred?'★':'☆'}</span> 별표 <Keys keys={bindings['review.star']}/></button>;
  /** 이 판에서 내 학습에서 뺀다(2026-11-12). Z로 되돌린다. */
  function exclude(){if(!disabled&&!advancing&&task&&!view.blocked?.includes('학습일'))onAction({kind:'exclude'});}
  function rate(selfRating:BankRating){if(!locked&&task?.answer)onAction({kind:'rate',selfRating});}
  // 문항 타이머(2026-11-11): 문제 0초 → 답 보기, 해설 40초 0초 → Again(사용자 선택).
  const [timerOn,setTimerOn]=useTimerOn();
  const timer=useQuizTimer({
    phase:task&&!view.finished?`${task.id}:${task.answer?'answer':'question'}`:null,
    seconds:task?.answer?ANSWER_SECONDS:questionSeconds(mcq&&task?.question.format!=='ox'?'mcq':task?.question.format??'basic'),
    enabled:timerOn,running:!locked&&!editing&&!mineMode&&!memoEditing&&(!!task?.answer||imagesReady),
    onExpire:()=>{if(task?.answer)rate('Again');else reveal();},
  });
  function toggleTimer(){setTimerOn(!timerOn);heading.current?.focus({preventScroll:true});}
  const [titleHidden,setTitleHidden]=useLectureNameHidden();
  const hideTitle=hideableTitle&&titleHidden;
  function toggleMode(){setMode(mode==='mcq'?'recall':'mcq');setPicked(new Set());setPlaced([]);heading.current?.focus({preventScroll:true});}
  useEffect(()=>{
    const handler=(event:KeyboardEvent)=>{
      const target=event.target as HTMLElement;
      if(event.defaultPrevented||event.isComposing||!task)return;
      if(document.querySelector('dialog[open], [role="dialog"][aria-modal="true"]')||target.closest('input,textarea,select,[contenteditable="true"]'))return;
      // 스페이스는 이 화면에서 쪽을 내리지 않는다 — 답을 본 뒤·누르고 있을 때·저장 중에도(2026-11-12: 아래 바가 위아래로 움직였다).
      // 버튼·링크에 포커스가 있으면 브라우저가 그것을 누르게 둔다.
      const onControl=!!target.closest('button,a,summary');
      if(event.code==='Space'&&!onControl)event.preventDefault();
      if(event.repeat||locked)return;
      // 키는 사용자가 바꿀 수 있다(2026-12-03 custom-shortcuts). 아래 주석의 키 이름은 기본값이고, 행동 표는 shortcuts/catalog.ts의 review.*다.
      // 글자 키는 자판 자리로 읽는다 — 한글 입력 상태에서도 된다.
      const token=keyToken(event);
      const action=matchAction(bindings,'review',task.answer?'back':'front',token);
      if(!action)return;
      // 버튼·링크에 포커스가 있으면 Space·Enter는 브라우저가 그것을 누르게 둔다.
      if(onControl&&(token==='Space'||token==='Enter'))return;
      // 할 수 있는 행동일 때만 키를 삼킨다(타이머가 꺼져 있으면 Tab은 평소대로 포커스를 옮긴다).
      const act=(run:()=>void)=>{event.preventDefault();run();};
      const n=Number(/^review\.pick([1-9])$/.exec(action)?.[1]??0);
      if(n){
        // 답 보기 전 1–9: 순서 맞추기는 그 번호 단계를 놓거나 빼고, 아니면 화면에 보이는 선지
        // (객관식 모드 선지·문항 자체 선지, 또는 V로 편 단답·나열 선지)에서 그 번호를 고른다. 선지가 5개 이상일 수 있다.
        if(orderShown&&orderItems){const item=orderItems[n-1];if(item)act(()=>place(item.id));return;}
        const shown=mcq?mcq.choices:recall?(choices?recall:[]):hiddenChoices?[]:task.question.options;
        const option=shown[n-1];
        if(option)act(()=>pick(option.id));
        return;
      }
      switch(action){
        // 되돌리기: Z, Ctrl+Z, ⌘+Z(2026-11-12). 버튼에 포커스가 있어도 된다.
        // 단답·나열 선지를 편 채면 먼저 그것을 접는다 — 가장 최근 동작이 「선지 보기」이므로.
        case 'review.undo':if(recallOpen)act(hideChoices);else if(view.canUndo)act(()=>onAction({kind:'undo'}));break;
        case 'review.pause':if(timerOn)act(timer.togglePause);break;
        case 'review.timer':act(toggleTimer);break;
        // 기억 확인형(recall_first)은 먼저 떠올린 뒤 선지를 본다 — 첫 Space·Enter는 선지를 펴고, 다음이 답 보기다(2026-12-03, 예전 풀이 화면과 같게).
        case 'review.reveal':act(()=>{if(hiddenChoices)showChoices();else reveal();});break;
        case 'review.revealOnly':act(()=>reveal(false));break;
        case 'review.mode':act(toggleMode);break;
        case 'review.choices':if(recallClosed)act(showChoices);else if(recallOpen)act(hideChoices);break;
        // 순서 맞추기: Backspace로 마지막 단계를 뺀다.
        case 'review.unplace':if(orderShown&&orderItems&&placed.length)act(()=>setPlaced(placed.slice(0,-1)));break;
        case 'review.clue':if(clue)act(toggleClue);break;
        case 'review.star':if(starShown)act(toggleStar);break;
        // 메모(2026-12-09-quiz-memo): 답을 본 뒤 M으로 메모 입력을 연다. 메모 칸을 꺼 두었으면 듣지 않는다.
        case 'review.memo':if(memoBox.current)act(()=>memoBox.current?.edit());break;
        // 제외는 Del(2026-12-03). 5는 선지 번호와 겹쳐서 4지선다에서 손이 미끄러지면 문제가 빠졌다.
        case 'review.exclude':act(exclude);break;
        case 'review.skip':if(!view.blocked?.includes('학습일'))act(()=>onAction({kind:'skip'}));break;
        default:{const rating=RATINGS[RATING_ACTIONS.indexOf(action)];if(rating)act(()=>rate(rating));}
      }
    };
    window.addEventListener('keydown',handler);return()=>window.removeEventListener('keydown',handler);
  },[locked,task,picked,placed,orderShown,orderItems,imagesReady,hiddenChoices,recallClosed,recallOpen,choices,choicesSeen,view.mapSeen,view.canUndo,view.blocked,timerOn,timer.togglePause,mcq,mode,recall,clue,clueOpen,bindings,starShown,starred]);
  const done=Math.min(view.position,view.count);
  const head=<header className="mq-solve-head">
    <p className="mq-kicker">
      {/* 기록은 평가마다 저장된다. 풀이를 멈추고 시작 화면(오늘 현황)으로 간다. */}
      <button type="button" className="quiz-back" disabled={disabled||advancing} onClick={onToday}><svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M10 3 5 8l5 5"/></svg>뒤로</button>
      <span className="mq-badge">복습 퀴즈</span>{title&&!hideTitle&&<span className="mq-solve-title">{title}</span>}</p>
    {!view.finished&&<span className="main-quiz-tools">
      {hideableTitle&&<Toggle checked={titleHidden} className="mq-timer-switch"
        onChange={next=>{setTitleHidden(next);heading.current?.focus({preventScroll:true});}}>강의명 숨기기</Toggle>}
      <span className="mq-timer">
        {timerOn&&task&&<span role="timer" aria-label={`${timer.paused?'일시정지 · ':''}남은 시간 ${timer.left}초`}
          className={`mq-timer-left${timer.paused?' is-paused':''}${timer.left<=5?' is-low':''}`}>{timer.paused&&<i aria-hidden="true">멈춤</i>}{timer.left}초</span>}
        <Toggle checked={timerOn} className="mq-timer-switch" onChange={toggleTimer}>타이머</Toggle>
      </span>
      <Toggle checked={mode==='mcq'} className="mq-timer-switch mq-mode-switch" disabled={!!task?.answer} onChange={toggleMode}>객관식</Toggle>
      {onMap&&<button className="pill-button" disabled={disabled||advancing} onClick={onMap}>문항 지도</button>}
      <details ref={menu} className="main-quiz-menu"><summary className="pill-button">더 보기</summary>
        <div className="mq-menu-pop" onClick={e=>{if((e.target as HTMLElement).closest('button'))menu.current?.removeAttribute('open');}}>
          {!task?.answer&&<button disabled={locked} onClick={()=>reveal(false)} aria-keyshortcuts={ariaKeys(bindings['review.revealOnly'])}>답만 보기 <Keys keys={bindings['review.revealOnly']}/></button>}
          <button disabled={disabled||advancing||!!view.blocked?.includes('학습일')} onClick={()=>onAction({kind:'skip'})} aria-keyshortcuts={ariaKeys(bindings['review.skip'])}>이 문제 보류 <Keys keys={bindings['review.skip']}/></button>
          <button disabled={disabled||advancing||!task||!!view.blocked?.includes('학습일')} onClick={exclude} aria-keyshortcuts={ariaKeys(bindings['review.exclude'])}>이 문제 제외 <Keys keys={bindings['review.exclude']}/></button>
          {task&&editPath&&!mineQuestion&&<button disabled={disabled||advancing} onClick={()=>setEditing(true)}>문제 수정·제보</button>}
          {mineTools&&!mineQuestion&&<button disabled={disabled||advancing} onClick={()=>setMineMode('new')}>이 자리에 새 문제</button>}
          {mineTools&&!mineQuestion&&<button disabled={disabled||advancing} onClick={()=>setMineMode('copy')}>복사해서 고치기</button>}
          {mineTools&&mineQuestion&&<button disabled={disabled||advancing} onClick={()=>setMineMode('edit')}>내 문제 고치기</button>}
          {mineTools&&mineQuestion&&<button disabled={disabled||advancing} onClick={()=>void removeMine()}>내 문제 지우기</button>}
          {/* 기록은 평가마다 저장된다. 이 버튼은 풀이를 멈추고 오늘 현황(시작 화면)으로 간다. */}
          <button disabled={disabled||advancing} onClick={onToday}>오늘 현황 보기</button>
          {/* 단축키는 설정에서 바꾼다(2026-12-08-settings-hub). 설정의 뒤로가기로 이 문항 그대로 돌아온다. */}
          {task&&<button onClick={()=>openSettings({settingsSection:'shortcuts',settingsShortcut:{context:'review',phase:task.answer?'back':'front'}})}>단축키 지정</button>}
        </div>
      </details></span>}
  </header>;
  if(view.finished)return <section className="mq-done">{head}
    <div className="mq-today mq-done-card is-done"><div className="mq-today-text"><h2><Icon.check/>{doneTitle??'오늘 학습 완료!'}</h2>
      <p>이번 회차 <b>{view.count}</b>장{cardLine(view.summary)?` · ${cardLine(view.summary)}`:''}</p></div>
      <div className="root-actions"><button className="pill-button" disabled={disabled||!view.canUndo} onClick={()=>onAction({kind:'undo'})}>되돌리기 <Keys keys={bindings['review.undo']}/></button>
        {onExtra&&<button className="pill-button" disabled={disabled} onClick={onExtra}>추가 학습</button>}
        <button className="mq-start-button" disabled={disabled} onClick={onToday}>오늘 현황으로</button></div></div>
    <details className="mq-more"><summary>학습 기록·남은 범위</summary><RootSummaryPanel summary={view.summary}/></details></section>;
  return <section className="quiz main-quiz-solve is-solving" aria-busy={advancing}>
    {head}
    <div className="quiz-progress bank-progress mq-solve-progress"><h2 className="main-quiz-question-heading" ref={heading} tabIndex={-1}>문항 {view.position+1} / {view.count}</h2>
      <span className="mq-track" aria-hidden="true"><i style={{width:`${view.count?done/view.count*100:0}%`}}/></span>
      {task&&tierPath&&!mineQuestion&&<span className="bank-tags mq-tier">
        <label className={`bank-tier-control${task.question.tier==='Essential'?' is-essential':''}`} title="내 계정의 이 문제에만 적용됩니다. 중요도가 목표 기억률을 정하고, 높이면 더 자주·낮추면 덜 자주 복습합니다. Must-Know: 교수의 직접·간접적인 필수 지식 강조·출제 예고 / Core: 학습목표·기출 / Important: 강조·임상 중요 / Optional: 기타 세부사항">
          내 중요도{' '}
          <select aria-label="내 문제 중요도" value={task.question.tier} disabled={disabled||tierBusy}
            onChange={event=>void changeTier(event.target.value as BankTier)}>
            {(Object.keys(TIER_LABEL) as BankTier[]).map(tier=><option key={tier} value={tier}>{TIER_LABEL[tier]}</option>)}
          </select>
        </label>
        {task.question.targetMastery!=null&&<span className="bank-target" title="새 평가부터 이 목표 기억률로 복습 간격을 정합니다(Quiz Bank와 같은 방식). 실제 기억률을 잰 값은 아닙니다.">
          목표 {Math.round(task.question.targetMastery*100)}%</span>}
        {task.question.personalTier&&<button className="is-quiet bank-tier-reset" disabled={disabled||tierBusy}
          title={`원래 중요도: ${TIER_LABEL[task.question.originalTier??'Core']}`} onClick={()=>void changeTier(null)}>원래대로</button>}
      </span>}</div>
    {view.blocked&&<p role="alert">{view.blocked}</p>}
    {editNote&&<p className="bank-note mq-edit-note" role="status">{editNote}</p>}
    {task&&task.prerequisite&&<p className="mq-edited mq-prerequisite"><span className="tag">선행 문항</span></p>}
    {task&&task.question.personalEdited&&<p className="mq-edited"><span className="tag">내 수정본</span></p>}
    {mineQuestion&&<p className="mq-edited"><span className="tag">내 문제</span></p>}
    {mineMode&&task&&mineBase&&<MineQuestionDialog base={mineBase} mode={mineMode} questionId={task.question.question_id}
      onClose={()=>setMineMode(null)} onSaved={note=>{setMineMode(null);setEditNote(note);onMineChanged?.();}}/>}
    {editing&&task&&editPath&&<PersonalQuestionDialog path={editPath(task.question.question_id)} questionId={task.question.question_id}
      answerVisible={!!task.answer} onClose={()=>setEditing(false)} onSaved={(result,reset)=>{
        setEditing(false);onEdited?.(result);
        setEditNote(reset?'원본으로 되돌렸습니다.':(result.highlighted?'강조 제보를 보냈습니다.':'관리자에게 전달했습니다.')+(result.question.personalEdited?' 내 수정본을 저장했습니다.':''));
      }}/>}
    {advancing&&<p className="bank-note" role="status">불러오는 중…</p>}
    {/* 카드 안 형제의 key는 서로 달라야 한다 — 같으면 React가 앞 문항 본문을 지우지 못해 다음 문항 위에 남는다(2026-12-01). */}
    {task&&<div className={`quiz-card bank-card mq-card${task.answer?' is-answered':''}${starShown&&!starInBar?' has-star':''}`}>
      {/* 별표: 좁은 화면은 문제 카드 안 오른쪽 위, 중요도 바로 아래(2026-12-08-star-in-card 사용자 「문제 박스 안 오른쪽 위에, 중요도 아래쯤」). */}
      {starShown&&!starInBar&&starButton('mq-star')}
      {(()=>{
        // 네 묶음(문제 · 정답·해설 · 메모 · 근거 슬라이드)을 설정한 차례로 그린다. 답을 보기 전에는 문제만 있다.
        // 가로줄은 문제 묶음과 그 이웃 사이에만 선다(안키의 `hr id=answer` 자리).
        const answer=task.answer;
        const blocks:Record<SolveBlock,ReactNode>={
          question:<>
            <QuestionBody key={`question:${task.id}`} question={task.question} answer={task.answer} picked={picked}
            onStimuliReady={ready=>setImageState({taskId:task.id,ready})} photoViewer onPick={pick} disabled={locked}
            showOptions={mcq?true:recall?choices||!!task.answer&&choicesSeen:!hiddenChoices} showChoiceScore={false} markChoices
            recallChoices={mcq?.choices??recall??undefined} choiceCorrectIds={mcq?mcq.correct:recallSet?.correct} choiceHint={!mcq}
            choiceNotes={task.answer?.mcqWrongNotes} choiceGroups={(mcq??recallSet)?.groups} pickKeys={n=>ariaKeys(bindings[`review.pick${n}`])}/>
            {orderShown&&orderItems&&<RootOrder key={`order:${task.id}`} items={orderItems} placed={placed} disabled={locked}
              correct={task.answer?.orderCorrectIds} onToggle={place} pickKeys={n=>ariaKeys(bindings[`review.pick${n}`])}
              slots={orderSlots??undefined} notes={task.answer?.mcqWrongNotes}/>}
            {/* 예습 퀴즈와 같은 알약 버튼(2026-11-15 사용자). 문항마다 접힌 채로 시작하고 H로도 편다. */}
            {clue&&<div className="quiz-hint mq-clue"><button type="button" className="quiz-hint-toggle" disabled={locked} onClick={toggleClue}
              aria-expanded={clueOpen} aria-keyshortcuts={ariaKeys(bindings['review.clue'])}>
              <svg className="quiz-hint-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M9 18h6m-5 3h4M9 15c0-2-3-3-3-7a6 6 0 0 1 12 0c0 4-3 5-3 7"/></svg>
              <span>{clueOpen?'힌트 접기':'힌트 보기'}</span> <Keys keys={bindings['review.clue']}/>
              <svg className="quiz-hint-chevron" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="m4 6 4 4 4-4"/></svg>
            </button>{clueOpen&&<p>{clue}</p>}</div>}
            {recallClosed&&<button className="is-quiet" disabled={locked} onClick={showChoices} aria-keyshortcuts={ariaKeys(bindings['review.choices'])}>{orderRecall&&!orderSlots?'순서 맞추기':'선지 보기'} <Keys keys={bindings['review.choices']}/></button>}
            {recallOpen&&<button className="is-quiet" disabled={locked} onClick={hideChoices} aria-keyshortcuts={ariaKeys([...(bindings['review.choices']??[]),...(bindings['review.undo']??[])])}>{orderRecall&&!orderSlots?'순서 맞추기 접기':'선지 접기'} <Keys keys={bindings['review.choices']}/></button>}
            {hiddenChoices&&<button className="is-quiet" disabled={locked} onClick={showChoices}>선지 보기</button>}
          </>,
          answer:answer&&<AnswerBody question={task.question} answer={answer} reviewInline={false}/>,
          memo:answer&&mineBase&&answer.memo!==undefined&&solveShown(solve,'memo')&&<MemoBox key={`memo:${task.id}`} handle={memoBox} keys={bindings['review.memo']}
            value={answer.memo} disabled={disabled||advancing}
            path={`${mineBase}/questions/${encodeURIComponent(task.question.question_id)}/memo`} onEditing={setMemoEditing} onError={onError}
            onSaved={memo=>onMemo?.(task.question.question_id,memo)}/>,
          slides:answer&&solveShown(solve,'slides')&&<AnswerSlides key={`slides:${task.id}`} answer={answer}/>,
        };
        const shown=solve.order.filter(id=>blocks[id]);
        return <>
          {shown.map((id,i)=><Fragment key={id}>
            {i>0&&(id==='question'||shown[i-1]==='question')&&<hr className="quiz-line"/>}
            {blocks[id]}
          </Fragment>)}
          {answer&&<AnswerRecords task={task}/>}
        </>;
      })()}
    </div>}
    <div className="quiz-bar bank-solve-bar" aria-label="자기평가">
      <button className="quiz-undo" disabled={disabled||advancing||!view.canUndo} onClick={()=>onAction({kind:'undo'})} aria-keyshortcuts={ariaKeys(bindings['review.undo'])}>되돌리기 <Keys keys={bindings['review.undo']}/></button>
      {/* 넓은 화면: 되돌리기와 Again(답 전에는 답 보기) 사이(2026-12-09-star-bar-pc 사용자 「pc 버전에서 … 되돌리기와 again 사이로」). */}
      {starShown&&starInBar&&starButton('quiz-undo mq-star')}
      {task?.answer?RATINGS.map((rating,i)=><button key={rating} className={`quiz-grade is-${rating.toLowerCase()}`} disabled={locked}
        onClick={()=>rate(rating)} aria-keyshortcuts={ariaKeys(bindings[RATING_ACTIONS[i]])}><span className="quiz-grade-name">{rating}<Keys keys={bindings[RATING_ACTIONS[i]]}/></span></button>):
        hiddenChoices?<button className="quiz-submit" disabled={locked} onClick={showChoices} aria-keyshortcuts={ariaKeys(bindings['review.reveal'])}>선지 보기 <Keys keys={bindings['review.reveal']}/></button>:
        <button className="quiz-submit" disabled={locked||!task||!imagesReady} onClick={()=>reveal()} aria-keyshortcuts={ariaKeys(bindings['review.reveal'])}>답 보기 <Keys keys={bindings['review.reveal']}/></button>}
      <button className="quiz-undo quiz-exclude" disabled={disabled||advancing||!task||!!view.blocked?.includes('학습일')} onClick={exclude} aria-keyshortcuts={ariaKeys(bindings['review.exclude'])}>제외하기 <Keys keys={bindings['review.exclude']}/></button>
    </div>
  </section>;
}

/**
 * 참고 슬라이드 아래에 두는 이 문항의 기록(2026-11-08 사용자 지시). 회차 전체 메모는 서버가 이미 걸렀다.
 * 슬라이드가 원본 열기를 주므로 원본 링크는 슬라이드가 없을 때만 보인다.
 */
function AnswerRecords({task}:{task:NonNullable<RootView['task']>}) {
  const a=task.answer!;
  const opinions=(a.reviewNotes??[]).filter(r=>r.opinion);
  const notes=(a.reviewNotes??[]).filter(r=>!r.opinion);
  const links=a.pdfSlides?.length||a.jokboPdfSlides?.length?[]:a.sourceLinks??[];
  const records=hasAnswerReview(a)||notes.length>0||links.length>0;
  return <>
    {opinions.map((r,i)=><p key={i} className="bank-note mq-opinion"><b>검토 의견</b> {r.note}{r.suggested_answer&&` · 검토가 낸 정답: ${r.suggested_answer}`}</p>)}
    {records&&<details className="mq-records"><summary>이 문항 검토 기록</summary>
      <AnswerReviewItems answer={a}/>
      {notes.map((r,i)=><p key={i}><b>{r.source} · {r.verdict==='wrong'?'오류 지적':'판단 유보'}</b> {r.note}{r.suggested_answer&&` · 검토 제안: ${r.suggested_answer}`}</p>)}
      {links.map((s,i)=><p key={i}><a href={s.url} target="_blank" rel="noreferrer">{s.label}</a></p>)}
    </details>}
    {(task.helped||!task.attempted)&&<p className="bank-note mq-help-note">지도·선지 열람과 답만 보기는 따로 기록됩니다. 자기평가는 네 단계 중 자유롭게 고르세요.</p>}
  </>;
}
