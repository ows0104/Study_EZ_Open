param([Parameter(Mandatory)][string]$Helper)
$ErrorActionPreference = 'Stop'
. $Helper
$script:scenario = ''
$script:stored = ''
$script:calls = @()
$script:added = $null
function global:gcloud {
  $global:LASTEXITCODE = 0
  $script:calls += ($args[0..2] -join ' ')
  if ($args[1] -eq 'create') {
    if ($script:scenario -eq 'create_failed') { $global:LASTEXITCODE = 1 }
    return
  }
  if ($args[2] -eq 'access') {
    if ($script:scenario -in @('no_version', 'latest_disabled')) { $global:LASTEXITCODE = 1; return }
    $target = $args[([array]::IndexOf($args, '--out-file') + 1)]
    [IO.File]::WriteAllBytes($target, (New-Object Text.UTF8Encoding $false).GetBytes($script:stored))
    return
  }
  if ($args[2] -eq 'add') {
    if ($script:scenario -eq 'add_failed') { $global:LASTEXITCODE = 1; return }
    $file = ($args | Where-Object { $_ -like '--data-file=*' }) -replace '^--data-file=', ''
    $script:added = [IO.File]::ReadAllBytes($file)
    return
  }
  throw ('Unexpected cloud call: ' + ($args -join ' '))
}
# 이름, 저장된 값, 넣으려는 값, 이미 있는 비밀인가, 기대 결과(throw = 실패해야 함)
$cases = @(
  @('same', 'postgres://u:p@h/db', 'postgres://u:p@h/db', $true, 'unchanged'),
  @('changed', 'old-token', 'new-token', $true, 'added'),
  @('case_differs', 'Token', 'token', $true, 'added'),
  @('trailing_newline_stored', "token`n", 'token', $true, 'added'),
  @('non_ascii', '값-1', '값-1', $true, 'unchanged'),
  @('no_version', '', 'token', $true, 'added'),
  @('latest_disabled', 'token', 'token', $true, 'added'),
  @('new_secret', '', 'token', $false, 'added'),
  @('create_failed', '', 'token', $false, 'throw'),
  @('add_failed', 'old', 'new', $true, 'throw')
)
foreach ($case in $cases) {
  $script:scenario, $script:stored, $value, $exists, $expected = $case
  $script:calls = @(); $script:added = $null
  $existing = if ($exists) { @('studyez-fixture', 'other') } else { @('other') }
  $failed = $false; $result = $null
  try { $result = Sync-StudyEZSecret -Name studyez-fixture -Value $value -Project fixture -Existing $existing }
  catch { $failed = $true }
  $adds = @($script:calls | Where-Object { $_ -eq 'secrets versions add' }).Count
  if ($expected -eq 'throw') {
    if (-not $failed) { throw "Accepted a failed cloud call: $($script:scenario)" }
    continue
  }
  if ($failed -or $result -ne $expected) { throw "Wrong outcome for $($script:scenario): $result" }
  if ($expected -eq 'unchanged' -and $adds -ne 0) { throw "Added a version for an unchanged value: $($script:scenario)" }
  if ($expected -eq 'added') {
    if ($adds -ne 1) { throw "Expected exactly one new version: $($script:scenario)" }
    if ([Text.Encoding]::UTF8.GetString($script:added) -cne $value) { throw "Stored bytes differ from the value: $($script:scenario)" }
  }
  if ($exists -and ($script:calls -contains 'secrets create studyez-fixture')) { throw "Recreated an existing secret: $($script:scenario)" }
  if (-not $exists -and ($script:calls -contains 'secrets versions access')) { throw "Read a secret that does not exist: $($script:scenario)" }
}
Write-Output ('PASS: ' + $cases.Count + ' isolated secret sync scenarios; no cloud calls')
