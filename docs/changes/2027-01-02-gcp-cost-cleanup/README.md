# 구글 클라우드 비용 정리 — 비밀값 버전·앱 이미지 (2027-01-02)

## Intent

사용자(01-02): 「구글클라우드에서 3만원씩 나가고 있어. 도대체 뭐지?」 → 「구글 클라우드부터」.
2026-12 청구 ₩30,551 가운데 Secret Manager ₩22,503, Artifact Registry ₩3,892. 실제 서버(Cloud Run)는 ₩1,316이다.

## 원인 (프로젝트 meddeck-503318, 2027-01-02 읽기 전용 확인)

- **비밀값 버전.** Secret Manager는 살아 있는 버전 수로 과금한다. `server/deploy.ps1`의 `Sync-Secret`이
  값이 그대로여도 실행할 때마다 `gcloud secrets versions add`를 불렀다. studyez 비밀 넷에 265개가 쌓였고 전부 켜져 있다
  (`studyez-database-url` 68, `studyez-runner-token` 67, `studyez-r2-access-key-id` 65, `studyez-r2-secret-access-key` 65).
  마지막 버전은 2026-11-05다 — 그날부터 배포는 `scripts/ci_deploy.py`가 하고, 그쪽은 비밀을 건드리지 않는다.
  `studyez-api` 배포본 531개는 모두 비밀을 `latest`로만 읽는다.
- **앱 이미지.** `cloud-run-source-deploy` 저장소(31 GB)에 정리 규칙이 없다. `studyez-api` 이미지가 배포마다 하나씩
  532개(2026-08-16 ~ 12-29) 남았다. 서비스에는 10월 배포본을 가리키는 꼬리표가 103개 있다.

## 변경 (이 PR)

- 새 `server/deploy-secrets.ps1`의 `Sync-StudyEZSecret`: 지금 최신 버전을 파일로 받아(`--out-file`) 바이트가 같으면
  `unchanged`를 돌려주고 아무것도 더하지 않는다. 다르거나, 버전이 없거나, 최신이 꺼져 있으면 새 버전을 넣는다.
  `deploy.ps1`은 이 함수를 쓰고 비밀마다 「(그대로)」·「(새 버전)」을 찍는다.
- `docs/deployment.md`에 버전 과금과 이미지 정리 규칙을 적는다.
- `cleanup-policy.json`: `studyez-api` 이미지를 최근 10개만 남기고 14일 지난 것을 지우는 규칙(적용은 아래 운영 작업).

서버 앱 코드·DB·웹·CI 배포 경로는 바뀌지 않는다. `meddeck-*`·`lecture-notes-*` 비밀과 이미지는 손대지 않는다.

## 운영 작업 (되돌릴 수 없음 — 사용자 승인 뒤에만)

1. studyez 비밀 넷에서 최신 하나를 뺀 옛 버전 261개 폐기(`gcloud secrets versions destroy`).
2. 저장소에 `cleanup-policy.json` 적용(`gcloud artifacts repositories set-cleanup-policies cloud-run-source-deploy
   --location asia-northeast3 --policy cleanup-policy.json`). 옛 이미지 약 520개가 지워지고, 그 이미지를 쓰는 옛 배포본으로는
   되돌릴 수 없다.
3. `studyez-api`의 10월 꼬리표 103개 제거(`gcloud run services update-traffic --remove-tags`). 트래픽 100 %는 그대로다.

결과는 이 절 아래에 적는다.

## Test

- `tests/development/check_deploy_secrets.ps1`(가짜 gcloud, 클라우드 호출 없음) 10가지: 같은 값·바뀐 값·대소문자만 다름·
  저장본 끝 줄바꿈·한글 값·버전 없음·최신 꺼짐·새 비밀·생성 실패·저장 실패. Windows PowerShell 5.1과 pwsh 7 둘 다 통과.
- `python -m pytest tests/development/test_server_deploy.py tests/development/test_hardening.py
  tests/contracts/test_packaging.py tests/development/test_ci_scope.py` 33개 통과(가짜 클라우드로 `deploy.ps1` 전체를 도는 검사 포함).
- 실제 Secret Manager에 읽기만(쓰기 호출은 막고): 지금 `server/.env` 값으로 넷 다 `unchanged` — 배포해도 새 버전이 안 생긴다.
