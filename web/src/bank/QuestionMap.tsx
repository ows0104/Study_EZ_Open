/** 문항 지도(docs/changes/2026-12-01-question-map-split). 준비된 문항을 선행 문항으로 이은 그래프 한 장.
 *  화면 전체를 쓰고, 누르지 않아도 전체가 보인다. 휠로 확대, 끌어서 이동, 문항을 고르면 이어진 문항과 전문이 보인다. */
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import type { RootMapData, RootQuestionMapRow } from '../types/rootLearning';
import { layoutQuestionMap, NODE_H, NODE_W } from './questionMapLayout';
import { toCssPx } from "../uiScale";

const TIER_LABEL:Record<string,string>={Essential:'Must-Know',Core:'Core',Important:'Important',Optional:'Optional'};
const TIERS=['Essential','Core','Important','Optional'];
const cut=(text:string,n:number)=>{const s=text.replace(/\s+/g,' ').trim();return s.length<=n?s:s.slice(0,n-1)+'…';};
/** 빈칸 표시({{c1}} 등)는 지도 한 줄에서 밑줄로 줄인다. */
const stem=(text:string)=>text.replace(/\{\{c\d+\}\}/g,'___');
type Box=[number,number,number,number];

export function QuestionMap({map,title='강의 전체',onBack,backTo='question',onConcept}:{map:RootMapData;title?:string;onBack?:()=>void;
  /** 개념 지도가 있는 판에서만 준다: 같은 열람 기록 안에서 개념 지도로 바꿔 본다. */
  onConcept?:()=>void;
  backTo?:'question'|'today'|'back'}) {
  const rows:RootQuestionMapRow[]=map.questionMap??[];
  const layout=useMemo(()=>layoutQuestionMap(rows),[rows]);
  const byId=useMemo(()=>new Map(rows.map(r=>[r.questionId,r])),[rows]);
  const numberOf=useMemo(()=>new Map(layout.boxes.map(b=>[b.id,b.n])),[layout]);
  const full:Box=[0,0,layout.width,layout.height];
  const [view,setView]=useState<Box>(full);
  const [picked,setPicked]=useState<string|null>(null);
  const svg=useRef<SVGSVGElement>(null);
  // 창 아래 끝까지 채운다(개념 지도와 같은 방식).
  const frame=useRef<HTMLDivElement>(null);
  const [frameH,setFrameH]=useState<number|null>(null);
  useLayoutEffect(()=>{
    const place=()=>{const f=frame.current;if(f)setFrameH(Math.max(420,Math.floor(toCssPx(innerHeight-(f.getBoundingClientRect().top+scrollY)))));};
    place();addEventListener('resize',place);return()=>removeEventListener('resize',place);
  },[]);
  const drag=useRef<{x:number;y:number;vx:number;vy:number;moved:boolean}|null>(null);
  const viewRef=useRef(view);viewRef.current=view;
  useEffect(()=>{setView([0,0,layout.width,layout.height]);setPicked(null);},[layout]);
  const scale=()=>{const r=svg.current!.getBoundingClientRect(),v=viewRef.current;return {r,s:Math.max(v[2]/r.width,v[3]/r.height)};};
  // 휠은 React가 passive로 붙여 막을 수 없다. 직접 붙인다.
  useEffect(()=>{
    const el=svg.current;if(!el)return;
    const wheel=(e:WheelEvent)=>{
      e.preventDefault();
      const {r,s}=scale(),v=viewRef.current,k=e.deltaY>0?1.15:1/1.15;
      if(v[2]*k>layout.width*3&&v[3]*k>layout.height*3||v[2]*k<NODE_W)return;
      const mx=v[0]+v[2]/2+(e.clientX-r.left-r.width/2)*s,my=v[1]+(e.clientY-r.top)*s;
      setView([mx-(mx-v[0])*k,my-(my-v[1])*k,v[2]*k,v[3]*k]);
    };
    el.addEventListener('wheel',wheel,{passive:false});
    return()=>el.removeEventListener('wheel',wheel);
  },[layout]);
  const near=useMemo(()=>{
    if(!picked)return null;
    const set=new Set([picked]);
    for(const e of layout.edges)if(e.from===picked||e.to===picked){set.add(e.from);set.add(e.to);}
    return set;
  },[picked,layout]);
  const chosen=picked?byId.get(picked):null;
  const counts=TIERS.map(t=>[t,rows.filter(r=>r.tier===t).length] as const).filter(([,n])=>n>0);
  const befores=chosen?layout.edges.filter(e=>e.to===chosen.questionId).map(e=>e.from):[];
  const afters=chosen?layout.edges.filter(e=>e.from===chosen.questionId).map(e=>e.to):[];
  return <section className="main-quiz-map mq-qmap">
    <h2 className="sr-only">문항 지도</h2>
    <div ref={frame} className="main-quiz-tree-frame mq-qmap-frame" style={frameH==null?undefined:{height:frameH}}>
      {onBack&&<button type="button" className="quiz-back mq-map-back" onClick={onBack}
        aria-label={backTo==='today'?'오늘 추천으로 돌아가기':backTo==='question'?'문제로 돌아가기':'뒤로'}>
        <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M10 3 5 8l5 5"/></svg>
        {backTo==='today'?'오늘':backTo==='question'?'문제':'뒤로'}</button>}
      <div className="mq-qmap-stage">
        <p className="mq-qmap-legend">
          <b>{title} · 문항 지도</b> {rows.length}문항 · 선행 {layout.edges.length}줄
          {counts.map(([t,n])=><span key={t} className={`mq-qmap-key is-${t}`}>{TIER_LABEL[t]} {n}</span>)}
          <span className="mq-qmap-hint">왼쪽이 뿌리, 오른쪽이 그 위에 선 문항 · 휠 확대 · 끌어서 이동</span>
          <button type="button" className="pill-button" onClick={()=>setView(full)}>전체</button>
          {onConcept&&<button type="button" className="pill-button mq-qmap-concept" onClick={onConcept}>개념 지도</button>}
        </p>
        {rows.length===0?<p className="notice" role="status">이 강의에는 그릴 문항이 없습니다.</p>:
        <svg ref={svg} className="mq-qmap-svg" viewBox={view.join(' ')} preserveAspectRatio="xMidYMin meet" role="img"
          aria-label={`문항 ${rows.length}개의 선행 관계`}
          onPointerDown={e=>{drag.current={x:e.clientX,y:e.clientY,vx:view[0],vy:view[1],moved:false};}}
          onPointerMove={e=>{const d=drag.current;if(!d)return;
            if(!d.moved&&Math.abs(e.clientX-d.x)+Math.abs(e.clientY-d.y)<5)return;
            if(!d.moved){d.moved=true;svg.current?.setPointerCapture(e.pointerId);}
            const {s}=scale(),v=viewRef.current;setView([d.vx-(e.clientX-d.x)*s,d.vy-(e.clientY-d.y)*s,v[2],v[3]]);}}
          onPointerUp={e=>{const d=drag.current;drag.current=null;if(d?.moved)return;
            const id=(e.target as Element).closest('[data-question]')?.getAttribute('data-question')??null;
            setPicked(p=>id===p?null:id);}}
          onPointerCancel={()=>{drag.current=null;}}>
          {layout.edges.map(e=>{const on=near&&(e.from===picked||e.to===picked);
            return <path key={e.from+'>'+e.to} className={`mq-qmap-edge${on?' is-on':near?' is-off':''}`} d={e.d}/>;})}
          {layout.aloneY!==null&&<text className="mq-qmap-alone" x={layout.boxes.find(b=>b.alone)!.x} y={layout.aloneY}>
            혼자 선 문항 {layout.aloneCount}개 — 선행도 없고, 이 문항을 딛고 선 문항도 없다</text>}
          {layout.boxes.map(b=>{const q=byId.get(b.id)!;
            return <g key={b.id} data-question={b.id} transform={`translate(${b.x},${b.y})`}
              className={`mq-qmap-node is-${q.tier}${picked===b.id?' is-picked':near?near.has(b.id)?'':' is-off':''}`}>
              <title>{`${b.n}. [${TIER_LABEL[q.tier]??q.tier}] ${stem(q.question)}\n→ ${q.answer}`}</title>
              <rect width={NODE_W} height={NODE_H} rx={6}/>
              <text x={8} y={17} className="mq-qmap-q">{b.n}. {cut(stem(q.question),q.figures?21:23)}</text>
              <text x={8} y={33} className="mq-qmap-a">→ {cut(q.answer,25)}</text>
              {q.figures>0&&<text x={NODE_W-7} y={16} className="mq-qmap-mark" textAnchor="end">▣</text>}
            </g>;})}
        </svg>}
      </div>
      {chosen&&<aside className="mq-qmap-panel" aria-label="고른 문항">
        <p className="mq-qmap-panel-head"><span className={`mq-qmap-key is-${chosen.tier}`}>{TIER_LABEL[chosen.tier]??chosen.tier}</span>
          <span>{numberOf.get(chosen.questionId)}번{chosen.page?` · p.${chosen.page}`:''}</span>
          <button type="button" className="pill-button" onClick={()=>setPicked(null)}>닫기</button></p>
        <p className="mq-qmap-panel-q">{stem(chosen.question)}</p>
        <p className="mq-qmap-panel-a">{chosen.answer}</p>
        {([['먼저 풀 문항',befores],['이 문항을 딛고 선 문항',afters]] as const).map(([label,ids])=>ids.length>0&&<div key={label}>
          <h3>{label} {ids.length}</h3>
          <ul>{ids.map(id=><li key={id}><button type="button" onClick={()=>setPicked(id)}>
            {numberOf.get(id)}. {cut(stem(byId.get(id)!.question),60)}</button></li>)}</ul></div>)}
      </aside>}
    </div>
  </section>;
}
