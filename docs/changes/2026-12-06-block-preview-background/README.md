# 블럭 예습 일괄: GPT 탭을 뒤에서 열기

- 날짜: 2026-12-06
- 앞 작업: [블럭 예습 링크 일괄 만들기](../2026-12-05-block-preview-batch/README.md)(#339)의 후속
- 브랜치: `claude/block-preview-background`

## 의도

#339의 「블럭 예습 링크」는 1분마다 ChatGPT 탭을 새로 열면서 그 탭을 앞으로 띄웠다.
도는 동안 사람이 다른 일을 할 수 없다. 탭을 뒤에서 연다.

## 찾은 것

`chatgpt-share.js`는 탭이 가려져 있으면(`document.hidden`) 공유 링크 만들기를 건너뛰었다.
그래서 #339에서도 다음 편의 탭이 뜨면 앞 편의 탭이 가려지고, 그 탭을 다시 열어 볼 때까지 링크가
저장되지 않았을 수 있다(답이 1분 안에 끝나지 않으면). 탭을 뒤에서 열려면 이것부터 풀어야 한다.

## 바꾼 것

| 곳 | 내용 |
|---|---|
| `bridge/background.js` | 요청에 `background: true`가 있고 자동전송이며, 이 Chrome에 **그 자동전송의 동의**(`studyez-consent:auto-v1:<provider>:<mode>`)가 이미 있을 때만 `chrome.tabs.create({active:false})`. 동의가 없으면 확인 카드를 눌러야 하므로 앞에 띄운다. 그 밖의 요청은 지금처럼 앞에 연다. |
| `bridge/chatgpt-share.js` | 가려진 탭에서도 끝난 턴을 확인하고 API로 공유 링크를 만든다. 화면을 눌러야 하는 공유 대화상자 대비책만 가려진 탭에서 실패로 넘겨, 바깥 재시도 간격(30초~2분) 뒤 다시 본다. |
| `bridge/manifest.json`, `protocol.js` | 1.3.26 |
| `web/src/bridge/version.ts`, `previewBridge.ts` | `BACKGROUND_TAB_MIN_VERSION = "1.3.26"`, 요청의 `background?` 칸 |
| `web/src/calendar/BlockPreviewBatch.tsx` | 일괄 전송에 `background: true`. 안내 문구를 설치된 브리지 버전에 맞게 |
| `tests/bridge/test_background_tab.cjs` | 동의 있을 때만 뒤에서 · 플래그/자동전송 없으면 앞 · 동의 키가 `chatgpt-bridge.js`와 같음 · 가려진 탭도 확인 · 가려진 탭은 대화상자 안 염 |

1.3.26 미만 확장은 `background` 칸을 모르고 지금처럼 앞에 연다. 패널이 그 사실을 안내한다.

학생판(스토어·사이트 ZIP)도 `chatgpt-share.js`를 그대로 싣는다. 학생의 개인 대화 탭도 가려진 채로 링크가
저장된다. 탭을 뒤에서 여는 것은 자동전송에만 있으므로 학생판에는 해당이 없다(자동전송 거절).

## 검사

- `node --test tests/bridge/*.cjs` 128개 통과, `pytest tests/bridge` 9개 통과
- `npm --prefix web run typecheck`, `npm --prefix web run build` 통과
- `web/tests/block-preview.test.cjs` 5개 통과
- 실제 ChatGPT에서 가려진 탭의 첨부·전송·답·공유 링크는 **아직 확인하지 않았다**. 관리자 Chrome에서 확장을
  다시 로드(1.3.26)한 뒤 첫 실제 블럭 실행이 확인이다. 가려진 탭에서 첨부나 전송이 멈추면 그 탭을 앞으로 가져와 본다(이것도 미확인).
