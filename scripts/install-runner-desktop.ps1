<# Create a console-free desktop shortcut. Does not change login scheduled tasks.

   다른 학번의 러너는 -Runs(그 학번의 runs 폴더, 안에 runner-profile.json)와 -Name(바로가기에 붙을 이름)을 준다:
       scripts\install-runner-desktop.ps1 -Runs D:\studyez-b2\runs -Name "26학번"
   둘 다 안 주면 예전과 같다. #>
[CmdletBinding()]
param(
    [string]$Destination = [Environment]::GetFolderPath('Desktop'),
    [string]$Runs = '',
    [string]$Name = ''
)
$ErrorActionPreference = 'Stop'
$runnerRepo = Split-Path -Parent $PSScriptRoot
$runnerConfig = Get-Content -LiteralPath (Join-Path $runnerRepo '.venv/pyvenv.cfg')
$runnerHome = ($runnerConfig | Where-Object { $_ -match '^home\s*=\s*(.+)$' } | Select-Object -First 1) -replace '^home\s*=\s*', ''
$runnerPython = Join-Path $runnerHome.Trim() 'pythonw.exe'
if (-not (Test-Path -LiteralPath $runnerPython)) { throw 'pythonw.exe를 찾지 못했습니다.' }
if (-not (Test-Path -LiteralPath $Destination -PathType Container)) { throw '바로가기를 둘 폴더가 없습니다.' }
$runnerShell = New-Object -ComObject WScript.Shell
if ($Runs -and -not (Test-Path -LiteralPath (Join-Path $Runs 'runner-profile.json') -PathType Leaf)) {
    throw '그 runs 폴더에 runner-profile.json이 없습니다. 프로필 없이 띄우면 첫 학번 러너가 됩니다.'
}
if ($Runs -and -not $Name) { throw '-Runs를 주면 -Name(바로가기 이름)도 주세요.' }
$runnerShortcutName = if ($Name) { "Study EZ 러너 ($Name).lnk" } else { 'Study EZ 러너.lnk' }
$runnerShortcutPath = Join-Path $Destination $runnerShortcutName
$runnerTemporaryPath = Join-Path $Destination (([guid]::NewGuid().ToString('N')) + '.lnk')
# WScript.Shell.Save uses an ANSI filename on some English Windows installations.
# Save with an ASCII basename, then let PowerShell handle the Unicode rename.
$runnerShortcut = $runnerShell.CreateShortcut($runnerTemporaryPath)
$runnerShortcut.TargetPath = $runnerPython
$runnerShortcut.Arguments = if ($Runs) { '-m runner.desktop --runs "{0}"' -f (Resolve-Path -LiteralPath $Runs).Path } else { '-m runner.desktop' }
$runnerShortcut.WorkingDirectory = $runnerRepo
$runnerShortcut.Description = '러너 켜기·끄기, 강의별 예습·복습 시작·중지·취소. 켜 둔 채 열면 15초 뒤 자동 시작.'
$runnerIcon = Join-Path $runnerRepo 'runner/studyez.ico'
$runnerShortcut.IconLocation = if (Test-Path -LiteralPath $runnerIcon) { "$runnerIcon,0" } else { "$runnerPython,0" }
try {
    $runnerShortcut.Save()
    Move-Item -LiteralPath $runnerTemporaryPath -Destination $runnerShortcutPath -Force
} finally {
    if (Test-Path -LiteralPath $runnerTemporaryPath) {
        Remove-Item -LiteralPath $runnerTemporaryPath -Force
    }
}
if (-not (Test-Path -LiteralPath $runnerShortcutPath -PathType Leaf)) { throw '바로가기를 저장하지 못했습니다.' }
Write-Output $runnerShortcutPath
