# 가입 때 이름 받기 — 배포 준비

## 코드 리뷰·검증 결과
- 서버 `-m tests cohort_people`·`withdrawal`·`startup_auth` 통과(2026-12-17). 새 `naming`: 승인 전 이름 적기, 422 세 가지(빈 이름·41자·줄바꿈),
  관리 목록에 이름, 안 적은 사람도 그대로 이용, 일반 회원은 계정 목록 403. 탈퇴 때 이름 비움.
- 서버 전체 `-m tests`(2026-12-18): 188개 중 185 통과. `test_route_contract`는 새 경로 `PUT /api/me/name`을 목록에 올려 통과시켰다.
  남은 2개(`test_root_map_tree`·`test_root_map_tree_v3`)는 로컬 서버 venv에 `pymupdf`가 없어 import에서 멈춘 것으로 이 변경과 무관하다(CI에서 확인).
- 웹 `typecheck`·`build` 통과, `tests/toggles.test.cjs` 2/2, `pytest tests/bridge` 9/9.
- 화면(고정물 `web/tests/signup-name.html`, 가짜 API): 승인 대기에서 「  홍  길동 」 → 「홍 길동」 저장 뒤 문구가 승인 대기로 바뀜,
  `?page=users`에 이름 열과 「안 적음」, `?page=ask` 띠에서 저장하면 띠가 닫히고 「나중에」는 계정 설정값으로 남음.
- 리뷰에서 고친 것: 설정 → 계정에서 이름을 적어도 아래 화면의 띠가 남던 것(저장 알림으로 닫는다). 줄바꿈이 공백으로 바뀌어 통과하던 것(다듬기 전에 검사).
- 남은 위험: 이름은 본인이 적는 값이라 사칭을 막지는 못한다. 운영자의 판단 재료일 뿐이다.

## 배포 대상 버전·순서·데이터 변경
1. **운영 DB(먼저, 사용자 승인 뒤)**: `profile.name VARCHAR(40) NOT NULL DEFAULT ''` 열 추가. `init-db`의 `ensure_columns`가 한다.
   멈춘 트랜잭션에 걸리면 사이트가 줄을 서므로 lock_timeout을 건 틀(`C:/sez/prod_initdb/apply.py`)로 돌린다.
2. 열 확인 뒤 PR Ready → 검사 → master 병합 → API(Cloud Run) → 웹(Pages) 자동 배포.

기존 줄은 이름이 빈 채로 남는다. 다른 표·기록은 그대로다.

## 배포 후 확인·롤백·필요한 사람 승인
- 확인: 라이브 `/api/health` SHA, 관리자 계정으로 `/api/me`에 `name`, 관리 → 계정에 이름 열, 설정 → 계정에서 이름 저장.
- 롤백: 코드 revert(이전 Cloud Run revision·Pages 배포). 열은 기본값이 있어 옛 코드와 같이 있어도 된다.
- 승인 필요: 1번(운영 DB 열 추가). 2026-12-17 요청은 구현까지이고 운영 DB 쓰기는 포함하지 않는다.
