# Main-Quiz v6 요청에 「족보 빼고 출제」 칸

## 무슨 일

2026-12-03 밤, 사용자: 「김은나가 올해 강의록을 완전히 바꿨어. 현재 너무 작년 족보의 자취를 따라가 차라리 족보를 완전 빼고
올해 강의록과 올해 강의록에 집중해서 다시 내줘.」(생식성장발달 1 · 261203_05 선천기형)

서버 요청에는 족보를 빼는 칸이 없었다. 자료는 `assets_now`가 등록된 올해 필기(S1)와 족보(S2)를 그대로 싣는다.

## 그날 운영에서 한 것

- 요청 함수의 `assets_now`를 감싸 족보를 뺀 요청을 넣었다(`C:\sez\req_v6_nojokbo.py`, job 820, 영수증
  `runs/_development/2026-12-01-v6-publish/receipt.jsonl`의 `v6-no-jokbo`).
- 출제는 15분에 끝났지만 러너의 게시가 409 「요청 후 원본 자료가 바뀌었습니다」로 실패했다. `put_result`가 지금 등록된
  자료(족보 포함)와 packet의 자료를 대조하기 때문이다. 요청을 넣기 전에 이 대조를 읽지 않았다.
- 남은 결과(`runs/_root-generation/b43c…/v6/result.json`)를 같은 `put_result`로 게시하되 대조에서만 족보를 뺐다
  (`C:\sez\put_nojokbo.py`). 선지·순서 자산은 러너 설치본의 업로드 코드로 올렸다(`C:\sez\upload_v6_assets.py`).
- 공개판 `auto-b43c3408…`: 과제 108개(이전 124개), S2 인용 0곳(이전 164곳). 이전 판에 쌓인 평가 29건(1명)은 이어지지 않았다.

사용자 12-04 「네, 넣어줘」 — 스크립트 둘로 돌아가지 않게 요청 칸으로 올린다.

## 고친 것

- `server/app/routes/root_generation.py`
  - `RequestIn.notesOnly`. v6(map-tree/6) 출제 요청에서만 받는다(다른 길·중복 재판정·재배치·보강과 함께면 422).
  - `assets_now(…, notes_only)`가 족보 자산을 뺀다. 요청(`submit`)과 게시 전 대조(`put_result`)가 packet의 `notesOnly`로 같은 기준을 쓴다.
  - packet에 `notesOnly: true`가 실린다(요청의 입력 정체에 든다). 응답(`public_job`)에도 `notesOnly`.
- `web/src/bank/RootGenerationPanel.tsx`: 「v6로 출제」를 체크하면 「족보 빼고 출제 (올해 필기만)」 칸이 보인다.
  실패한 요청을 「새로 출제」하면 원래 요청의 선택을 그대로 쓴다.
- 검사: `server/tests/test_root_generation_v6.py`(족보가 등록된 강의의 족보 뺀 요청·게시, map-tree/3와 함께면 422,
  같은 요청 ID에 다른 선택이면 409), `test_root_generation_columns.py`의 응답 기대값.

## 그대로인 것

- 등록된 족보 자산은 건드리지 않는다. 족보 풀기 화면·다음 요청의 기본(족보 포함)은 그대로다.
- 러너는 바꾸지 않았다. `root_v6.prepare`가 S2 없는 packet을 이미 받는다(재설치 불필요).
- 자동 요청은 족보를 뺀 요청을 넣지 않는다. 사람이 고를 때만이다.
- DB 변경 없음.

## 남은 것

- 공개된 판을 바꾸는 요청(`restart` + `replacePublished`)은 화면에 길이 없어 여전히 스크립트로 넣는다. 병합(=API 배포) 뒤에는
  `C:\sez\req_v6.py`의 요청 본문에 `notesOnly=True`만 더하면 되고, 게시는 러너가 그대로 한다.
- 검사: 서버 176개 중 174개 통과. `test_root_map_tree`·`_v3`는 로컬 서버 venv에 pymupdf가 없어 못 돈다(CI에서 돈다).
  웹은 `RootGenerationPanel.tsx`에 tsc 오류 없음(로컬 node_modules에 pdfjs-dist가 없어 `RootPdfSlides.tsx`는 CI에서 확인).
