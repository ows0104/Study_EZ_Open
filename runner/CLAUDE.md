# runner 작업 안내

자료를 찾고 생성기를 실행한 뒤 결과를 서버에 올린다.
명령은 [명령 안내](../docs/commands.md), 검사는 `python -m pytest tests/runner`다.
숨김 실행 중인 러너는 `powershell -File scripts/runner-status.ps1`로 상태 창을 연다.
로컬 로그·프로세스만 5초마다 읽어 현재 강의·단계·생존 신호를 표시하며 서버를 조회하지 않는다.
창을 닫아도 기존 러너는 계속 실행된다. 텍스트 표시는 `-Console`, 한 번만 확인은 `-Once`다.
상태 창은 기본 설치의 `pythonw.exe`로 직접 연다. uv 가상환경의 프록시는 검은 콘솔을
추가로 띄울 수 있으므로 `pyvenv.cfg`의 `home` 아래 실행 파일을 사용한다.
다른 세션의 검수는 `runs/status-jobs/*.json`에 `id`, `label`, `owner`, 프로젝트 상대 경로
`script`·`log`·`outputs`, 강의 ID별 제목 `targets`를 등록하면 같은 창에서 표시된다.
고정 강의 작업은 `run_id`도 지정한다. 실행 중인 프로세스로 활성 여부를 판단하며,
로그가 조용하다는 이유로 중단·실패를 표시하지 않는다. 시작 기록만 남은 작업은 실행 중으로 세지 않는다.
창 없는 새 작업은 `python -m runner.background --cwd <작업 폴더> --log <로그> -- <명령> <인수>`로 연다.
러너와 CLI의 하위 프로세스도 Windows `CREATE_NO_WINDOW`로 실행하며 검수 규칙은 바꾸지 않는다.

## 수정 위치

| 책임 | 파일 |
|---|---|
| CLI 옵션·분기 | `cli/` (`__main__.py`는 진입점) |
| 자료·강의 이름 | `filenames.py`, `watch.py`, `matching.py`, `blocks.py` |
| 실행 사이클·일꾼 | `cycle.py`, `agent.py` |
| quizgen 접점·계약 변환 | `deck.py` |
| Quiz Bank 처리·직접 업로드 | `bank.py` |
| 업로드·보류 판정 | `publish.py`, `gate.py` |
| 시도 위치·선택 | `runlayout.py`, `chosen.py`, `attempts.py` |
| 원본 판·내용 지문 | `fingerprint.py` |

## 지켜야 할 동작

- `deck.py`가 quizgen 접점을 맡고, `bank.py`는 quizbank를 하위 프로세스로 실행한다.
- `points` 일감은 `runner bank --points-only`로 원본 독립 포인트만 준비하며 문항 생성·업로드는
  하지 않는다. 완료 목록과 출처 이력은 `runs/<편>/bank/`에 보존하고 본 처리에서 재사용한다.
- 덱 성공은 종료 코드와 이번 실행 산출물을 함께 본다. 마지막 요약 출력도 실패할 수 있다.
- `BUILDING`·러너 잠금·업로드 직렬화는 같은 강의를 겹쳐 만들거나 반쪽 결과를 올리지 않게 한다.
- 세션 한도·동기화 대기는 재개 시각을 기록한다. 인증 거절은 재시도 상한이 있고 실패와 구분한다.
- 예습 링크의 원본은 서버다. 업로드 전에 동기화하고, 대화와 덱이 어긋나면 예습 덱을 보류한다.
- 누락·보류·하루 상한은 합계와 이유를 보고한다. 모두 같은 0으로 숨기지 않는다.
- 러너는 시간표로 이번 블럭의 대상 과목을 확인한다. 읽기 실패·블럭 없음·과목 없음이면
  업로드와 일감 처리를 중단하며 전체 과목으로 넓히지 않는다. 범위 밖의 일감은 보류한다.
  배포 사본에서는 `agent --timetable <원본 시간표 경로>`로 시간표 위치를 명시한다.
- `watch.DEFAULT_MAX_ITEMS` 같은 운영 상한은 사용자 결정 없이 바꾸지 않는다.

## 자료·시도 계약

파일명은 NFC 정규화 후 해석하며 `run_id`와 강의의 실제 식별자 `uid`를 구분한다.
선택교과 등 제외 대상은 `filenames.py`가 정의한다. 파일을 못 읽으면 이유를 보고한다.

보존 대상·현재 시도 선택은 `runlayout.py` 한 곳에서 정한다.
사람의 `HOLD`·`CHOSEN.json`·`preview.md`·`note.md`·연도 매칭 기록을
재생성 가능한 파일로 취급하지 않는다. [runs 구조](../docs/runs-layout.md)를 따른다.

`chosen`은 카드 해시와 사용자가 적은 이유를 기록한다. 선택한 카드와 배포 카드가
어긋나면 덱을 보류한다. `promote`는 선택한 결과를 배포 위치로 옮긴다.

## 족보

원본 없음(`absent`)과 원본이 있지만 미분할(`uncut`)을 구분한다.
미분할은 준비가 필요하며, 교수 변경으로 올해 출제분이 0인 경우와도 다르다.

컷은 `runs/_materials/<과목>/<판>/`에 둔다. 분할에는 과목 폴더,
생성기의 `--jokbo-dir`에는 컷 판 폴더를 전달한다.
옛 `_jokbo` 경로는 과거 설정을 재개할 때 여전히 읽을 수 있어야 한다.

현재 족보와 옛 판은 목차 제목으로 합치며 중복 연도는 추가하지 않는다.
올해 교수는 실제 필기 파일명 또는 예습 대상에서 읽는다.
`pack.find_jokbo`가 올해 교수 문항과 참고 문항을 나누므로 모든 생성 경로가 이를 공유한다.
정답 키가 겹치면 연도·번호뿐 아니라 강의 머리로 구분한다.

사례는 [runner 기록](../docs/archive/runner-cases.md),
최근 족보 결정은 [변경 전 문서](../docs/archive/2026-10-06-originals/runner/CLAUDE.md)에 있다.
