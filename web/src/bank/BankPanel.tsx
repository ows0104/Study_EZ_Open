import { useCallback, useState } from "react";
import { Link } from "react-router-dom";
import { bumpPreviewVersion } from "../bridge/previewBridge";
import { ActionCard, PanelGroup } from "../calendar/panelShared";
import { bankHref } from "../links";
import type { LectureDetail, LectureRef } from "../types/lectures";
import { useMe } from "../useMe";
import { MainQuizWatch } from './MainQuizWatch';
import { RootGenerationPanel } from './RootGenerationPanel';
import { useMainQuizEntry } from './useMainQuizEntry';

/** 웹 문항 생성 → CLI 검수·보완 → Main-Quiz 게시·학습. */
export function BankPanel({ lecture, detail }: { lecture: Pick<LectureRef, "subject" | "runId">; detail: LectureDetail }) {
  const isAdmin = Boolean(useMe()?.isAdmin);
  const bank = detail.bank;
  const [version,setVersion]=useState(0);
  const {entry,error}=useMainQuizEntry(lecture.subject,lecture.runId,true,version);
  const published=useCallback(()=>{setVersion(v=>v+1);bumpPreviewVersion();},[]);
  // 카드 수로 보인다(2026-12-01-card-count-today-all). 강의 목록 칸과 같은 서버 값.
  const cards=entry?.mode==='structured'?entry.overview.questionProgress:null;
  return (
    <>
      <PanelGroup tone="main" title="Main Quiz" note="개념과 학습 목표에 맞춰 복습">
        {error?<p role="alert" className="panel-hint">{error}</p>:!entry?<p className="panel-hint">학습 자료 확인 중…</p>:
          entry.mode==='structured'?<ActionCard shape="is-key" hit={<Link className="panel-action-hit" to={bankHref(lecture)}>
            <strong>공부하기</strong><small>{cards?`본 카드 ${cards.total-cards.unseen}/${cards.total} · 회상 가능 ${cards.retrieving+cards.retained}`:'검토된 학습 자료 준비됨'}</small>
          </Link>}/>:<p className="panel-hint">아직 공개된 Main-Quiz가 없습니다.
            {bank?.usable?<> <Link to={`${bankHref(lecture)}?legacy=1`}>옛 Quiz Bank 기록 보기 →</Link></>:null}</p>}
        {isAdmin?<RootGenerationPanel subject={lecture.subject} runId={lecture.runId} onPublished={published}/>:
          <MainQuizWatch subject={lecture.subject} runId={lecture.runId} onDone={published}/>}
      </PanelGroup>
      {isAdmin&&bank?.respondedAt&&<p className="panel-hint"><Link to={`/admin/bank-cards/${encodeURIComponent(lecture.subject)}/${encodeURIComponent(lecture.runId)}`}>기존 문항 검토·수정 →</Link></p>}
    </>
  );
}
