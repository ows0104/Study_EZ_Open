import { useState, type ReactNode } from "react";
import { ChatSplit } from "./ChatSplit";
import { api } from "../api";
import { absoluteUrl, extensionCompatible, extensionInstalled, extensionPossible, requestPreview } from "../bridge/previewBridge";
import { ExtensionSetup } from "../bridge/ExtensionSetup";
import type { LectureDetail, LectureRef } from "../types/lectures";
import { PromptEditor } from "./PromptEditor";
import { DEFAULT_REVIEW_PROMPT, REVIEW_PROMPT_TOKENS, renderReviewPrompt } from "../lecture/reviewPrompt";
import { usePersonalPrompt } from "../lecture/usePersonalPrompt";
import type { PreviewProvider } from "../types/lectures";
import { ActionCard, PanelGroup } from "./panelShared";
import { MyLinkEditor } from "./MyLinkEditor";
import { notePreviewAction } from "../usage";

/** 올해 강의록으로 복습한다. 예습 대화와 문제은행에서 독립된 개인 대화다. */
export function ReviewAction({ lecture, detail, base, onError, trailing, open, state, next, setup = true, compact = false, toolsOnly = false, sub = true }: {
  /** 강의 패널에서 복습 퀴즈 바로 뒤일 때 그 번호를 같이 쓴다(칸 순서는 설정에서 바뀐다, calendar/panelOrder.ts). */
  sub?: boolean;
  /** 참이면 단계 줄 없이 대화 도구만 그린다 — 강의 패널의 「더 보기」 안. */
  toolsOnly?: boolean;
  /** 강의 패널의 단계 꼴. 퀴즈 단추와 글자 링크만 늘 보이고 대화 만들기·설정은 접힌다(`PreviewAction`과 같다). */
  compact?: boolean;
  /** 머리 오른쪽 상태 한 줄과 「다음」 표시(강의 패널). */
  state?: ReactNode;
  next?: boolean;
  /** 거짓이면 브리지 설치 안내를 여기 두지 않는다 — 강의 패널이 아래에 한 번만 둔다. */
  setup?: boolean;
  lecture: Pick<LectureRef, "subject" | "runId">;
  detail: LectureDetail;
  base: string;
  onError: (message: string) => void;
  /** 같은 줄 끝에 붙는 버튼(2026-11 개편: 「복습 퀴즈」). */
  trailing?: ReactNode;
  /** 참이면 링크가 없어도 접지 않는다(강의 패널). */
  open?: boolean;
}) {
  const [busy, setBusy] = useState(false);
  const [showPrompt, setShowPrompt] = useState(false);
  const [showLink, setShowLink] = useState(false);
  /* 강의 패널: 브리지 설치 안내는 「＋ 만들기」를 눌렀을 때만 편다(2026-12-06 사용자). */
  const [showSetup, setShowSetup] = useState(false);
  const [provider, setProvider] = useState<PreviewProvider>(detail.myReview?.provider ?? "chatgpt");
  const promptStore = usePersonalPrompt("review", DEFAULT_REVIEW_PROMPT);
  const notes = detail.files.find((file) => file.kind === "notes_current");
  const saved = detail.myReview;
  const installed = extensionInstalled();
  const compatible = extensionCompatible();

  async function start() {
    if (!notes || busy || !promptStore.loaded) return;
    setBusy(true);
    notePreviewAction(base, "rcreate");
    try {
      const sources = [notes, ...detail.files.filter((file) => file.kind === "jokbo")];
      const files = await Promise.all(sources.map(async (file) => {
        const { url } = await api<{ url: string }>(`${base}/files/${file.id}?purpose=review_attach`);
        return { id: file.id, filename: file.filename, downloadUrl: absoluteUrl(url), contentType: file.contentType };
      }));
      await requestPreview({
        requestId: `${lecture.runId}-review-${performance.now()}`,
        lectureId: `${lecture.subject}/${lecture.runId}`,
        provider,
        mode: "review",
        prompt: renderReviewPrompt(promptStore.template, detail),
        files,
        autoSend: false,
      });
    } catch (cause) {
      onError((cause as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const control = (
    <>
      {/* C안(2026-11-07): 왼쪽은 처음엔 만들기(＋), 그 뒤엔 열기(↗). ▾에 새 대화 만들기·내 프롬프트 수정. */}
      {saved ? (
        <ChatSplit tone="review" linked
          main={<a className="chat-split-main" href={saved.conversationUrl} target="_blank" rel="noreferrer"
            onClick={() => notePreviewAction(base, "rmine")}><span aria-hidden="true">↗</span>개인 대화</a>}
          onRemake={notes && installed ? () => void start() : undefined}
          remakeDisabled={busy || !compatible || !promptStore.loaded}
          onPrompt={() => setShowPrompt(open => !open)} promptOpen={showPrompt}
          onLink={() => setShowLink(open => !open)} linkOpen={showLink} />
      ) : notes && installed ? (
        <ChatSplit tone="review"
          main={
            <button type="button" className="chat-split-main" aria-label="개인 대화 만들기"
              disabled={busy || !compatible || !promptStore.loaded} onClick={() => void start()}>
              <span aria-hidden="true">＋</span>{busy ? "여는 중…" : "개인 대화"}
            </button>
          }
          onPrompt={() => setShowPrompt(open => !open)} promptOpen={showPrompt}
          onLink={() => setShowLink(open => !open)} linkOpen={showLink} />
      ) : compact ? (
        /* 단계 줄에서는 오른쪽 단추 자리다. 왜 못 누르는지를 단추 글이 말한다.
           모바일의 「컴퓨터에서 만들기」는 그대로 둔다(2026-12-06 사용자: 「모바일에서는 컴퓨터에서 만들기 유지하자」). */
        notes && extensionPossible() ? (
          /* 확장이 없는 컴퓨터. 누르면 줄 아래에 브리지 설치 안내가 펴진다. */
          <button type="button" className="action-button is-review" aria-expanded={showSetup}
            onClick={() => setShowSetup(open => !open)}>＋ 만들기</button>
        ) : (
          <span className="action-button is-disabled" aria-disabled="true">
            {!notes ? "강의록 대기" : "컴퓨터에서 만들기"}
          </span>
        )
      ) : (
        <ActionCard shape="is-key is-faint is-empty"
          hit={<span className="panel-action-hit"><strong>개인 대화</strong>
            <small>{!notes ? "올해 강의록 대기" : extensionPossible() ? "확장을 설치하면 만듭니다" : "컴퓨터에서 만듭니다"}</small></span>} />
      )}
    </>
  );
  const extras = (
    <>
      {showLink ? <MyLinkEditor lecture={lecture} kind="review" current={saved} onDone={() => setShowLink(false)} /> : null}
      {promptStore.error && !showPrompt ? <p className="prompt-editor-error">{promptStore.error}</p> : null}
      {showPrompt ? <PromptEditor store={promptStore} detail={detail} provider={provider} onProvider={setProvider}
        kind="review" render={renderReviewPrompt} tokens={REVIEW_PROMPT_TOKENS} /> : null}
      {/* 단계 줄에서는 눌렀을 때만 편다. 깔려 있는데 버전이 낮으면 단추가 잠기므로 그때는 바로 보인다. */}
      {notes && !saved && setup && (!compact || showSetup || (installed && !compatible)) ? <ExtensionSetup /> : null}
    </>
  );
  const inner = <>{control}{compact || toolsOnly ? null : trailing}{extras}</>;
  if (toolsOnly) return <div className="step-tools"><h4>복습 대화</h4>{inner}</div>;
  if (compact) {
    /* 강의 패널의 마지막 단계 — 「어려우면 복습 대화도 추가」(2026-12-06 사용자의 학습 순서). 만드는 데 브리지가 필요한
       단계는 여기뿐이라 설치 안내도 여기 선다. */
    return (
      <PanelGroup tone="review" title="복습 대화" step sub={sub} state={state} next={next}>
        <div className="step-row">{control}</div>
        {/* 편집칸과 브리지 설치 안내는 줄 아래에 폭 전체로. */}
        <div className="step-extras">{extras}</div>
      </PanelGroup>
    );
  }
  return (
    <PanelGroup tone="review" title="복습" fold={!saved && !open} state={state} next={next}
      note={saved ? "오늘 강의록을 다시 읽는 대화" : "개인 링크 만들기"}>
      {inner}
    </PanelGroup>
  );
}
