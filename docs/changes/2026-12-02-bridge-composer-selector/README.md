# 브리지: ChatGPT 입력창을 다시 찾기

## Intent

2026-12-02 사용자 보고: 「복습 대화 만들기」를 누르면 확인 카드에
「입력창을 찾지 못했습니다. AI 서비스 로그인과 화면을 확인해 주세요.」가 뜬다.

## 원인

`findEditor`의 ChatGPT 선택자가 입력창 바깥에 `data-chatgpt-composer`가 있기를 요구했다.
2026-12-02 실제 chatgpt.com 새 대화 화면을 읽어 보니 그 표시가 문서 어디에도 없다(0개).
입력창 자체는 그대로다: `div[role=textbox][data-composer-markdown][contenteditable=true]`,
화면에 하나, `form[data-composer-placement=home]` 안. `#prompt-textarea`도 없다.

## 고친 것

- `bridge/chatgpt-bridge.js`: 바깥 표시 조건을 빼고 `[data-composer-markdown][contenteditable="true"]`로 찾는다.
  보이는 후보가 정확히 하나일 때만 쓰는 기존 보호는 그대로다.
- `tests/bridge/autosend-browser.html`: 모의 입력창을 오늘 화면 모양으로 바꿨다.

## 확인

- `python -m pytest tests/bridge` 9개 통과.
- 실제 화면에서 새 선택자가 보이는 입력창 하나를 돌려주는 것을 확인했다(읽기만, 전송 없음).
- 확인하지 못한 것: 실제 확장으로 첨부·전송까지 가는 전체 흐름. 파일 입력(accept 없는 것 하나)과
  「파일 등 추가」 버튼은 화면에 있으나, 전송 버튼은 글을 넣기 전에는 없어 보지 못했다.

## 배포

버전은 올리지 않았다(1.3.24). 학생판은 스토어 제출이 있어야 반영된다. 관리자판은 폴더를 다시 로드한다.
