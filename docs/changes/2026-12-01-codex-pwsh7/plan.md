# 계획

1. `studyez_llm/codex.py`: `pwsh_candidates()`·`pwsh_dir()`·`child_env()`의 PATH.
2. 검사 `tests/studyez_llm/test_codex.py`: 고르기·버전 선·샌드박스 실패·없을 때 경고·비Windows.
   공용 conftest가 검사 중 실제 `codex sandbox` 호출을 막는다.
3. `docs/commands.md` 「러너 기계 준비물」.
4. 기계: `C:\sez\pwsh7`에 7.7.0 zip(SHA256 릴리스 대조), 사용자 환경 변수 `STUDYEZ_PWSH`.
5. 러너 설치본 교체·재시작 뒤 실제 일꾼 rollout에서 `pwsh.exe`를 확인한다.
