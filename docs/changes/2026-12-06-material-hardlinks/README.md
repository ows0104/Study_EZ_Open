# 단계 작업 폴더의 재료를 복사 대신 하드링크로 (material-links/1)

## Intent

2026-12-06 사용자: 「StudyEZ와 관련된 것이 차지하는 로컬 용량이 폭주 중… 컴퓨터의 용량이 너무 부족해」.
측정하니 `runs/_root-generation`이 겉보기 169GB였고 거의 전부가 단계마다 복사된 슬라이드 PNG였다.
그날 기존 실행 폴더는 같은 내용 사본을 하드링크로 합쳐 94GB를 회수했다. 이 변경은 다시 쌓이지 않게 한다
(사용자 승인: 「1,2 둘 다 진행하자」 → 계획 제시 → 「네, 시작」).

## Spec

- 단계가 일꾼에게 주는 `work/material`은 실행의 `material/` 파일과 **같은 파일의 다른 이름**(하드링크)이다.
- 링크를 못 만드는 곳(다른 드라이브, 이름 1023개 한도)에서는 전처럼 복사한다. `STUDYEZ_MATERIAL_COPY=1`이면 항상 복사한다.
- 링크된 재료는 읽기 전용이다. 일꾼이 자기 폴더에서 재료를 고쳐 원본을 바꿀 수 없다.
  끝난 뒤의 `Model changed original material` 검사와 `validate_stage`의 재료 해시 검사는 그대로다(내용 해시만 본다).
- 프롬프트·과제문·영수증·ledger·검증 규칙·출제 정책은 바꾸지 않는다. 기존 실행 폴더도 그대로 통과한다.

## 바꾼 곳

| 파일 | 내용 |
|---|---|
| `quizbank/material_links.py` (새 파일) | `link_tree`·`link_file`·`remove_tree`·`write_bytes`·`write_text` |
| `runner/root_native_json.py` | 단계 작업 폴더 재료: `copytree` → `link_tree` |
| `runner/root_front.py` | 앞 단계 네 곳 같은 변경 |
| `runner/root_v6.py` | v6 단계 같은 변경 |
| `quizbank/connection_generate_v4.py` | 이른 검토의 재료 사본(`.early/m<b>`) |
| `quizbank/connection_batches.py` | 묶음별 재료(`.batches/<b>/material`) |
| `quizbank/connection_generate_v3.py` | `.early/m*` 지우기가 읽기 전용 이름도 지운다 |
| `quizbank/connection_dedupe.py` | 재실행 seed의 `_link`가 읽기 전용 이름을 지우고 다시 건다 |
| `quizbank/connection_generate.py` `prepare` | 아래 「구현 중 발견」 |

옛 복구 스크립트(`root_task_supplement`·`root_plan_repair`·`root_chunked_*`·`connection_parallel` 등)의 복사는 그대로 둔다.

## 구현 중 발견

`prepare()`는 실행·재개 때마다 `material/`의 쪽 PNG와 `.md`를 **제자리에서 다시 쓴다.** 복사 시절에는 무해했지만
링크에서는 끝난 단계가 보관한 이름까지 같이 써진다(쓰는 도중 죽으면 보관본까지 깨진다). 그래서
`write_bytes`로 바꿨다: 내용이 같으면 쓰지 않고, 다르면 이 이름만 새 파일이 되고 다른 이름은 옛 내용을 지킨다
(복사 시절과 같은 결과). 쪽 PNG는 `Pixmap.save(path)` 대신 `tobytes('png')`로 받아 비교한다.

## Test

- `tests/quizbank/test_material_links.py` 8개: 같은 파일을 공유하고 내용이 같다 / 링크된 이름으로 쓰면 막힌다 /
  이미 있는 이름은 덮어쓰지 않고 바꿔 단다 / 끄거나 링크가 실패하면 복사 / 읽기 전용 이름 지우기 /
  `inventory`가 링크를 받는다 / 같은 내용 다시 쓰기는 건너뛰고 다른 내용은 다른 이름을 안 바꾼다 / `write_text`가 `Path.write_text`와 같은 바이트.
- 기존 테스트 둘(`test_root_native_json`·`test_root_tier_recovery`의 material 변조)은 변조를 「파일 교체」로 바꿨다.
  제자리 쓰기는 이제 막히기 때문이고, 교체된 보관본이 검출되는 것은 전과 같이 확인한다.
- `python -m pytest tests/runner tests/quizbank`: 2203개 중 2202 통과. 남은 1개
  `test_shortcut_installer_supports_korean_filename_in_windows_powershell`은 이 worktree에 `.venv`가 없어서이며 이 변경과 무관하다.
- 실측(실제 실행 6dd70501의 `generation/material` 사본, 38.0MB, 83단계): 복사 3.08GB → 링크 8.2MB, 5.2초.
  `inventory(work/material) == inventory(material)`.

## 남은 일

- 병합 뒤 러너 설치본 교체(운영 세션과 조정). 교체 전에 시작한 실행은 옛 코드로 끝난다.
- 실제 Codex 일꾼이 읽기 전용 링크 재료를 문제없이 읽는지는 첫 운영 실행에서 확인한다
  (문제면 `STUDYEZ_MATERIAL_COPY=1`로 즉시 되돌릴 수 있다).
- 실행 폴더를 통째로 지울 때 읽기 전용 파일은 `shutil.rmtree`가 거절한다. `material_links.remove_tree`나
  `C:\sez\cleanup_replays.py`처럼 속성을 풀고 지운다.
