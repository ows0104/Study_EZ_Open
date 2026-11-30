# v5 prompts — provenance

root-generation/5 (요청 파이프라인 map-tree/4, docs/changes/2026-11-30-main-quiz-v5).

단계 이름은 `v5-<종류>…`이고, 지시문은 이 폴더 → `../v4` → `../v3` 순으로 찾는다(`runner/root_native_json.py` `prompt_folders`).
이 폴더에 같은 이름의 파일을 두면 /5만 그 지시문을 읽는다.

핵심 단계는 새 지시문이 없다. 범위 판정·지도 확인·문항 검토·맥락 판정·지도 구조 교정은 `../v4`·`../v3`의 것을 그대로 읽고,
지도 정리는 `../v4/normalize.md`, 의학 검토는 /2의 것이다. 최초 출제의 과제문만 /5의 것이다: `../map-tree/bank-task-v5.md`
(`bank-task-v4.md`에 족보 문항 색인·대비 쌍·사슬 지시를 더했다).

이 파일 자체는 실행 지문(`_prompt_hash`)에 들어간다. 고치면 진행 중인 /5 실행은 `--resume <이유>`가 필요하다.
