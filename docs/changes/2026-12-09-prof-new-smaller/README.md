# 캘린더 「New」 글씨 조금 작게

- Intent: 사용자 2026-12-09 「캘린더에 보이는 New 글씨크기를 조금만 줄여줘」.
- 변경: `web/src/styles/base.css` `.prof-tag.is-new`에 `font-size: 9.5px`(기존 `.prof-tag` 10.5px). 연도 두 자리 표시는 그대로.
- 범위: 웹 표시만. 서버·DB·문항 변경 없음.
- 같은 날 추가(사용자 「조금만 더 줄여줘」): 9.5px → 9px.
