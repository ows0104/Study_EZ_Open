/** 문항 지도 배치(docs/changes/2026-12-01-question-map-split R1). 그리기와 따로 두어 검사할 수 있게 한다.
 *
 *  왼쪽이 뿌리(선행이 없는 문항), 오른쪽으로 갈수록 그 위에 선 문항이다. 한 문항의 열은 선행 가운데 가장 깊은 것 다음이다.
 *  열 안에서는 선행들이 놓인 높이의 평균에 맞춰 놓아 선이 덜 엇갈리게 한다. 선행도 없고 위에 선 문항도 없는 문항은
 *  아래에 따로 모은다. 돌고 도는 선행은 멈추지 않고 그 한 줄만 건너뛴다(순서가 먼저인 쪽이 뿌리). */
import type { RootQuestionMapRow } from '../types/rootLearning';

export const NODE_W=250, NODE_H=42, GAP_X=70, GAP_Y=8, PAD=20, ALONE_GAP=12, ALONE_TOP=58;

export type QuestionMapBox={id:string; n:number; x:number; y:number; depth:number; alone:boolean};
export type QuestionMapEdge={from:string; to:string; d:string};
export type QuestionMapLayout={boxes:QuestionMapBox[]; edges:QuestionMapEdge[]; width:number; height:number;
  /** 「혼자 선 문항」 머리글의 y. 없으면 null. */
  aloneY:number|null; aloneCount:number; skipped:[string,string][]};

export function layoutQuestionMap(rows:RootQuestionMapRow[]):QuestionMapLayout {
  const index=new Map(rows.map((r,i)=>[r.questionId,i]));
  const skipped:[string,string][]=[];
  // 선행: 지도에 있는 문항만, 자기 자신·중복 제외.
  const wanted=new Map(rows.map(r=>[r.questionId,[...new Set(r.prerequisites)].filter(p=>index.has(p)&&p!==r.questionId)]));
  // 깊이를 정하면서 돌고 도는 줄을 찾는다. 지금 따라 내려가는 중인 문항을 다시 만나면 그 줄을 건너뛴다.
  const depth=new Map<string,number>(), open=new Set<string>(), pre=new Map<string,string[]>();
  const settle=(id:string):number=>{
    const known=depth.get(id);if(known!==undefined)return known;
    open.add(id);
    const kept:string[]=[];let deepest=-1;
    for(const p of wanted.get(id)!){
      if(open.has(p)){skipped.push([id,p]);continue;}
      kept.push(p);deepest=Math.max(deepest,settle(p));
    }
    open.delete(id);pre.set(id,kept);depth.set(id,deepest+1);
    return deepest+1;
  };
  for(const r of rows)settle(r.questionId);
  const above=new Map<string,number>(rows.map(r=>[r.questionId,0]));
  for(const kept of pre.values())for(const p of kept)above.set(p,above.get(p)!+1);
  const alone=rows.filter(r=>!pre.get(r.questionId)!.length&&!above.get(r.questionId)).map(r=>r.questionId);
  const aloneSet=new Set(alone);
  const linked=rows.filter(r=>!aloneSet.has(r.questionId)).map(r=>r.questionId);

  const at=new Map<string,{x:number;y:number}>();
  const columns=linked.reduce((m,id)=>Math.max(m,depth.get(id)!),-1)+1;
  for(let d=0;d<columns;d++){
    const want=new Map<string,number|null>();
    const column=linked.filter(id=>depth.get(id)===d);
    for(const id of column){const ps=pre.get(id)!;want.set(id,ps.length?ps.reduce((s,p)=>s+at.get(p)!.y,0)/ps.length:null);}
    column.sort((a,b)=>(want.get(a)??Infinity)-(want.get(b)??Infinity)||index.get(a)!-index.get(b)!);
    let y=PAD;
    for(const id of column){y=Math.max(y,want.get(id)??y);at.set(id,{x:PAD+d*(NODE_W+GAP_X),y});y+=NODE_H+GAP_Y;}
  }
  const right=Math.max(PAD+NODE_W,...[...at.values()].map(p=>p.x+NODE_W));
  const bottom=at.size?Math.max(...[...at.values()].map(p=>p.y+NODE_H)):PAD;
  let aloneY:number|null=null;
  if(alone.length){
    aloneY=at.size?bottom+ALONE_TOP-22:PAD+14;
    const top=at.size?bottom+ALONE_TOP:PAD+36;
    const perRow=Math.max(1,Math.floor((Math.max(right,PAD+4*(NODE_W+ALONE_GAP))-PAD+ALONE_GAP)/(NODE_W+ALONE_GAP)));
    alone.forEach((id,i)=>at.set(id,{x:PAD+(i%perRow)*(NODE_W+ALONE_GAP),y:top+Math.floor(i/perRow)*(NODE_H+GAP_Y)}));
  }
  const boxes=rows.map((r,i)=>({id:r.questionId,n:i+1,...at.get(r.questionId)!,depth:depth.get(r.questionId)!,alone:aloneSet.has(r.questionId)}));
  const edges:QuestionMapEdge[]=[];
  for(const id of linked)for(const p of pre.get(id)!){
    const a=at.get(p)!,b=at.get(id)!,x1=a.x+NODE_W,y1=a.y+NODE_H/2,x2=b.x,y2=b.y+NODE_H/2;
    edges.push({from:p,to:id,d:`M${x1},${y1} C${x1+GAP_X/2},${y1} ${x2-GAP_X/2},${y2} ${x2},${y2}`});
  }
  return {boxes,edges,skipped,aloneY,aloneCount:alone.length,
    width:Math.max(...boxes.map(b=>b.x+NODE_W),PAD+NODE_W)+PAD,height:Math.max(...boxes.map(b=>b.y+NODE_H),PAD+NODE_H)+PAD};
}
