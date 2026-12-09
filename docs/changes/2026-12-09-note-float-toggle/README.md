# 자유 노트 플로팅 켜고 끄기 (2026-12-09)

## Intent

사용자(12-09): 「현재 자유노트 플로팅이 있잖아. 그거 설정에서 끄고켜고 할 수 있게 해줄래? 기본 설정은 끈거.」

## 변경

- `web/src/notes/FloatingNotes.tsx`: 우측 하단 자유 노트 버튼은 계정 스위치 `studyez:notes-floating`(`useFlagPreference`, 기본 꺼짐)을 켠 경우에만 그린다.
  꺼져 있으면 버튼도 창도 없다. `/notes` 화면에서 안 뜨는 것은 그대로.
- `web/src/settings/SettingsPage.tsx`: 설정 「일반」에 「자유 노트 플로팅」 줄(공용 `<Toggle>`). 「초기화」는 꺼짐으로 돌린다.
- `web/src/notices/GuidePage.tsx`: 자유 노트 안내에 켜는 곳 한 줄.
- `web/tests/note-float.test.cjs`, 고정물 `web/tests/redesign-shell.tsx`에 플로팅 버튼.

값은 기존 `/api/me/preferences`에 계정별로 남는다. 서버·DB 변경 없음.
배포 뒤에는 지금까지 버튼을 보던 계정도 꺼진 채로 시작한다(값을 저장한 적이 없으므로 기본값).

## Test

- `npm run typecheck`, `node --test web/tests/note-float.test.cjs web/tests/toggles.test.cjs web/tests/settings-menu.test.cjs`.
- 고정물 `tests/redesign-shell.html?path=/settings`: 처음엔 스위치 꺼짐·버튼 없음, 켜면 버튼이 뜨고 사본에 "1".
