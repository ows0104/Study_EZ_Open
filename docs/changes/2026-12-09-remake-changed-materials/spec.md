# Spec

## 계약

`GET /api/admin/root-learning/lectures/{subject}/{run_id}/generation` 응답에 `materialsChanges`를 더한다(관리자 전용, 읽기만).

```json
"materialsChanges": [
  {"kind": "notes_current", "label": "올해 필기", "change": "new-file",
   "before": ["… v1.pdf"], "after": ["… v2.pdf"], "uploadedAt": "2026-12-08T04:11:00+00:00"}
]
```

- 지금 공개된 판(`RootControl.revision` = `auto-<id>`)의 packet sources와 지금 `bank_sources`를 종류별로 asset id로 비교한다.
  기존 `materialsChanged`와 같은 기준이며, `materialsChanged`는 그대로 둔다(= 비교 결과가 하나라도 다름).
- 족보 빼고 만든 판(`notesOnly`)은 족보를 비교하지 않는다(기존과 같음).
- `change`: 이전에 없던 종류가 생김 `added` · 지금 없어짐 `removed` · 파일명이 같은데 asset이 바뀜 `reuploaded` · 그 밖 `new-file`.
- `uploadedAt`: 지금 asset의 `uploaded_at`(없어진 경우 null).
- 공개판이 없거나 찾지 못하면 빈 목록.

## 화면

강의 패널 복습 퀴즈 줄(compact), 공개된 판의 「다시 만들기」에 색이 들 때 아래 한 줄(`step-make-note`):
`바뀐 자료: 올해 필기 새 파일 12/8 13:11 · 족보 다시 올림 12/8 15:23`. 단추 title에 종류별 「이전 → 지금」 파일명.
Main-Quiz 화면의 큰 패널에도 같은 줄.

## 수용 기준

- 종류별 네 모양과 notesOnly·공개판 없음이 서버 검사로 확인된다.
- 웹 검사: 색이 들 때만 줄이 보이고, 문구와 title이 맞다.

## 보존

DB 표·학습 기록·출제·러너 변화 없음. 학생 화면 변화 없음.
