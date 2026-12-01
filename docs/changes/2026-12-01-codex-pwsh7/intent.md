# Codex 일꾼 셸을 PowerShell 7로

## 문제
- 2026-12-01 `261202_06` 유전상담 예습이 「② 카드: items.raw.json 가 생기지 않았다」로 멈췄다.
- 일꾼은 카드 15장을 here-string + `WriteAllText`로 바르게 썼다. 그 뒤 8칸을 고치며
  `@'…'@ | & python.exe -`를 썼고, 그 8칸의 한글이 `?`가 됐다. 문지기(`encoding_guard`, #287)가 막았다.
- 11-09~11-29에 같은 길로 6편 8장이 깨진 채 게시됐었다.

## 원인 (실측)
- Codex CLI는 Windows에서 명령을 `powershell.exe -NoProfile -Command …`(5.1)로 띄운다.
- 5.1의 `$OutputEncoding`은 `us-ascii`로 고정이다. 외부 프로그램으로 가는 파이프가 ASCII가 된다.
  환경 변수·CLI 설정으로 못 바꾸고, `-NoProfile`이라 프로필로도 못 바꾼다.
  CLI가 앞에 붙이는 `[Console]::OutputEncoding`은 파이프와 무관하다.
- CLI는 PATH에서 `pwsh`를 먼저 찾는다. PowerShell 7은 `$OutputEncoding`이 UTF-8이다.

## 사용자 결정
- 「근본적으로 해결」 — 파이썬 쪽에서 파이프 스크립트를 거절하는 길(B)보다 셸을 바꾸는 길(A)을 먼저.

## 하지 않는 것
- `encoding_guard`는 그대로 둔다(pwsh가 없는 기계·Claude 일꾼의 안전망).
- 프롬프트는 바꾸지 않는다.
