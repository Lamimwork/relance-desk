# Desk Companion: installs (default) or removes (-Uninstall).
# 1) the Python environment, in .venv
# 2) hooks in the global Claude Code settings.json (a copy is kept as settings.json.before-companion)
# 3) a shortcut, so that it opens with Windows
param([switch]$Uninstall)
$ErrorActionPreference = 'Stop'
$folder = $PSScriptRoot
$python = "$folder\.venv\Scripts\python.exe"
$shortcut = Join-Path ([Environment]::GetFolderPath('Startup')) 'Desk Companion.lnk'
if (-not (Test-Path $python)) {
    py -3 -m venv "$folder\.venv"
    if ($LASTEXITCODE -ne 0) { throw 'Python 3.12 or later is needed (python.org).' }
}
if (-not $Uninstall) {
    & $python -m pip install --quiet --disable-pip-version-check -r "$folder\requirements.txt"
    if ($LASTEXITCODE -ne 0) { throw 'Could not install the packages; stopped here.' }
}
$action = if ($Uninstall) { 'off' } else { 'on' }
& $python "$folder\hooks.py" $action
if ($LASTEXITCODE -ne 0) { throw 'Could not change the hooks; stopped here.' }
if ($Uninstall) {
    if (Test-Path $shortcut) { Remove-Item $shortcut }
    'Removed. The copy running now closes the next time you sign out.'
} else {
    $s = (New-Object -ComObject WScript.Shell).CreateShortcut($shortcut)
    $s.TargetPath = "$folder\.venv\Scripts\pythonw.exe"
    $s.Arguments = '"' + "$folder\server.py" + '"'
    $s.WorkingDirectory = $folder
    $s.Save()
    Start-Process $shortcut
    Start-Sleep 3
    Start-Process 'http://127.0.0.1:8787/connect'
    'Done. Scan the QR code with the phone.'
}
