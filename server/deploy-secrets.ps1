# Dot-source only. Cloud calls execute only when the function is invoked.
#
# Secret Manager는 비밀의 개수가 아니라 살아 있는 버전 수로 과금한다. 값이 그대로인데도 배포마다
# 버전을 더해 2026-12에 네 비밀에 265개가 쌓였다(docs/changes/2027-01-02-gcp-cost-cleanup).
# 그래서 지금 최신 버전과 값이 같으면 더하지 않는다. Cloud Run은 `:latest`만 읽는다.
function Sync-StudyEZSecret {
  [CmdletBinding()]
  param([Parameter(Mandatory)][string]$Name,
        [Parameter(Mandatory)][string]$Value,
        [Parameter(Mandatory)][string]$Project,
        [string[]]$Existing = @())
  # 값은 임시 파일로만 오간다. 파이프로 넘기면 PowerShell이 끝에 줄바꿈을 붙여
  # 토큰이 한 글자 길어지고, 그러면 인증이 조용히 실패한다.
  $wanted = (New-Object Text.UTF8Encoding $false).GetBytes($Value)
  $new = [IO.Path]::GetTempFileName()
  $current = [IO.Path]::GetTempFileName()
  try {
    if ($Existing -contains $Name) {
      # 버전이 하나도 없거나 최신이 꺼져 있으면 실패한다. 그때는 새 버전을 넣는다.
      gcloud secrets versions access latest --secret $Name --project $Project --out-file $current 2>$null | Out-Null
      if ($LASTEXITCODE -eq 0 -and
          [Convert]::ToBase64String([IO.File]::ReadAllBytes($current)) -ceq [Convert]::ToBase64String($wanted)) {
        return 'unchanged'
      }
    } else {
      gcloud secrets create $Name --project $Project --replication-policy=automatic | Out-Null
      if ($LASTEXITCODE -ne 0) { throw "비밀 $Name 생성 실패 (종료 코드 $LASTEXITCODE)" }
    }
    [IO.File]::WriteAllBytes($new, $wanted)
    gcloud secrets versions add $Name --project $Project --data-file=$new | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "비밀 $Name 저장 실패 (종료 코드 $LASTEXITCODE)" }
    return 'added'
  } finally {
    Remove-Item -LiteralPath $new, $current -Force -ErrorAction SilentlyContinue
  }
}
