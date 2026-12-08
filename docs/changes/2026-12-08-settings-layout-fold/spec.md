# 설계

## 요구사항과 수용 기준

- `SettingsPage`는 `.settings-backdrop > .settings-dialog[role=dialog][aria-modal]`. 왼쪽 `role=tablist`(세로), 오른쪽 `role=tabpanel` 하나가 굴러간다.
  창이 떠 있는 동안 `<html>` overflow hidden — 아래 화면 스크롤 자리는 그대로다.
- `settingsSection`(layer.ts)은 탭으로 옮겨진다: start·accent → 일반, sidebar → 순서, shortcuts → 단축키, account → 계정.
- App: 설정이 떠 있어도 아래 화면을 숨기지 않고 `inert`로 둔다. 틀(bare·wide·solving·notes)은 아래 화면 주소를 따른다 —
  풀이 화면 위에서 열어도 좌측 메뉴가 튀어나오지 않는다. 옛 「설정 열 때 맨 위로·닫을 때 스크롤 되돌리기」는 지웠다(창이라 필요 없다).
- `POST /api/me/withdraw {email}`(require_approved_user): 이메일 불일치 422, 플랫폼 관리자 409, 성공 `{ok: true}` 뒤 화면이 로그아웃한다.

## 책임·입출력 계약·오류 상태

`server/app/withdrawal.py` — user_id를 가진 표는 기본이 익명화. 예외 목록: DELETED(user_shortcuts·user_preferences),
KEPT(spotter_*), SPECIAL(app_grant: studyez 줄만 삭제, bank_state_archive: id digest를 익명 ID로 다시 계산).
user_id가 아닌 사람 칸: AUTHOR_COLUMNS(notice.created_by, site_feedback.email, quiz_bank.responded_by, card_edit.edited_by,
prequiz_job.requested_by, quiz_bank_archive.deleted_by — 「manual:」 접두 유지), root_control.allowed_users에서 뺌.
`tests/test_withdrawal.py`가 사람을 가리키는 새 칸이 분류 없이 생기면 실패한다. 한 트랜잭션, 실패하면 아무것도 바뀌지 않는다.

## 보존·마이그레이션·호환성

스키마 변경 없음. 운영 DB 준비 없음. 기존 기록은 탈퇴한 사람 것만 익명 ID로 옮겨지고 지워지지 않는다(학습 기록 보존).
