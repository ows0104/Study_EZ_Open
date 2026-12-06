# 예습 대화 공유 페이지 새 형식 읽기

- 날짜: 2026-12-06
- 브랜치: `fix/preview-share-octane`

## 의도

12-06 20:18~20:22 의학연구 1 예습 퀴즈 네 편(261207_02·03·05·06)이 모두
「공유 페이지에서 대화를 못 찾았다」로 실패했다. ChatGPT 공유 페이지가 바뀌어 러너가 어떤 링크도
읽지 못한다(11-10에 읽었던 221111_02 링크도 같은 형식으로 바뀌었다). Quiz Bank 공유 답 회수
(`shared_bank.py`, `share_monitor.py`)도 같은 `preview.fetch`를 쓰므로 함께 막혀 있었다.

## 찾은 것

1. `Accept` 헤더 없이 부르면 대화 없는 3KB 미리보기 껍데기(`<title>이 채팅을 확인해 보세요</title>`)만 온다.
   `Accept: text/html`을 붙이면 680KB 전체 페이지가 온다.
2. 전체 페이지에 `streamController.enqueue`(React Router 스트림)가 없다. 대화는
   `<script id="octane-conversation-transcript" type="application/json">`의 `rows`에 있다.
   - 사람 발화: `frame.role = "user"`, `frame.text`
   - AI 발화: `frame.role = "assistant"`, `source.markdown`. 생성 UI로 그린 답은 `markdown`이 비고
     `source.dil.fallbackMarkdown`에 마크다운 전문이 있다(261207_02: 그림 상수 74개 중 본문은 모두 들어 있음, 차이는 제목 표기뿐).

## 바꾼 것

| 곳 | 내용 |
|---|---|
| `runner/preview.py` | 요청에 `Accept` 헤더. `_from_octane`을 먼저 시도(전략 이름 `octane transcript`), 답은 `markdown` → `fallbackMarkdown` → `frame.text` 순. 옛 스트림·JSON 훑기는 예비로 그대로 |
| `tests/runner/test_preview_octane.py` | 생성 UI 답·평문 답·껍데기 페이지·Accept 헤더·한쪽 발화만 있는 경우 |

검사(최소 글자 수, 양쪽 발화)와 실패 시 멈추는 동작은 그대로다.

## 검사

- `pytest tests/runner` 995개 통과. `test_desktop_control.py::test_shortcut_installer_supports_korean_filename_in_windows_powershell`
  하나는 worktree에서 경로를 못 찾아 실패(이 변경과 무관, preview를 쓰지 않음)
- 실제 링크: 실패한 다섯 링크(06은 두 개)와 221111_02 옛 링크 모두 `octane transcript`로 사람·AI 2발화, 3,391~5,936자

## 배포

러너는 git 병합으로 바뀌지 않는다. 병합 뒤 `.runtime` 설치본을 새로 깔고 러너를 교체한 다음, 실패한 네 편을 다시 돌린다.
