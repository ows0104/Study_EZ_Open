# 명세

- `studyez_llm.codex.child_env()`는 Windows에서 **샌드박스 사용자가 실행할 수 있는** PowerShell 7.7+가 있으면
  그 폴더를 PATH 맨 앞에 둔다. 예습·Main-Quiz·수선의 모든 Codex 일꾼이 이 환경으로 뜬다.
- 찾는 곳: `STUDYEZ_PWSH`(pwsh.exe 또는 그 폴더) → `%ProgramFiles%\PowerShell\7\pwsh.exe`. PATH는 보지 않는다.
- 쓰기 전에 `codex sandbox`로 한 번 띄워 버전을 읽는다(모델 호출 없음, 프로세스마다 한 번).
  - 7.7 미만은 쓰지 않는다 — CLI 안내문: 7.7 미만은 샌드박스에서 루트 드라이브 읽기 권한을 요구한다.
- 쓸 수 있는 것이 없으면 지금처럼 5.1로 돌고, 이유를 적은 경고 한 줄을 찍는다. 실패로 만들지 않는다.

## 실측으로 정한 것
| 놓은 곳 | 실제 `codex exec` 결과 |
|---|---|
| 작업 폴더 안에 푼 7.7.0 zip | pwsh 7.7.0, `utf-8`, 한글 바이트 온전 |
| winget(MSIX, WindowsApps 별칭) | CLI가 별칭을 고르지만 샌드박스에서 5.1로 돌아감 — `?? ? ?` |
| `%LOCALAPPDATA%\Programs\PowerShell\7` | 모든 명령이 `CreateProcessAsUserW failed: 5` — **5.1로 돌아가지 않고 죽는다** |
| `C:\sez\pwsh7`(상속 권한 Users:RX) | pwsh 7.7.0, `utf-8`, 한글 바이트 온전 |

셋째 줄 때문에 샌드박스 확인 없이 PATH에 올리지 않는다.
7.7.0은 MSI가 없다(MSIX·zip뿐). 다른 폴더에서 옮긴 파일은 옛 권한을 들고 오므로 `icacls <폴더> /reset /T`가 필요했다.
