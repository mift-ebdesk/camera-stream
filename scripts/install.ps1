# camera-stream installer (Windows) — thin bootstrap, no venv.
#
# Solves the chicken-and-egg only: finds Python (>= 3.10), pip-installs the
# camstream package, then delegates ALL other checks/fixes to
# `camstream doctor --fix`. On Windows the ffmpeg engine is the realistic
# path (PyGObject/GStreamer is not installed by this script).

param(
    [switch]$WhatIf,
    [switch]$Help
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot

if ($Help) {
    Write-Host @"
camera-stream installer (Windows)

Usage:
  install.cmd                 install camstream, then run `doctor --fix`
                              (winget Gyan.FFmpeg when missing; GStreamer not
                              installed on Windows — use the ffmpeg engine)
  install.cmd -WhatIf         print the fix plan without changing anything

No virtual environment is created (by design). Python >= 3.10 required.
"@
    exit 0
}

function Get-PythonExe {
    $py = Get-Command py -ErrorAction SilentlyContinue
    if ($py) { return $py.Source }
    $python = Get-Command python -ErrorAction SilentlyContinue
    if ($python) { return $python.Source }
    return $null
}

$pythonExe = Get-PythonExe
if (-not $pythonExe) {
    Write-Error "Python not found. Install Python 3.10+ (python.org or 'winget install Python.Python.3.12', tick 'Add to PATH')."
    exit 2
}
$versionText = & $pythonExe -c "import sys; print('%d.%d' % sys.version_info[:2])"
if (-not $versionText) {
    Write-Error "could not read the Python version."
    exit 2
}
$major, $minor = $versionText.Split(".")
if ([int]$major -lt 3 -or ([int]$major -eq 3 -and [int]$minor -lt 10)) {
    Write-Error "Python $versionText is too old — v2 needs Python >= 3.10."
    exit 2
}

Write-Host "ensuring pip and setuptools are current (PEP 660) ..."
& $pythonExe -m pip install --user --upgrade pip setuptools wheel 2>$null | Out-Null

if ($WhatIf) {
    Write-Host "PLAN (no changes):"
    Write-Host "  1) $pythonExe -m pip install --user -e `"$RepoRoot`""
    Write-Host "  2) $pythonExe -m camstream doctor --fix   (winget Gyan.FFmpeg when missing)"
    & $pythonExe -m camstream doctor --plan 2>$null
    exit 0
}

Write-Host "1/2  installing camstream (pip install --user -e .) ..."
& $pythonExe -m pip install --user -e $RepoRoot
if ($LASTEXITCODE -ne 0) {
    if (& $pythonExe -m pip install --user -e $RepoRoot 2>&1 | Select-String -Quiet "externally-managed") {
        Write-Error "system Python refuses pip installs (PEP 668). Use 'pipx install -e $RepoRoot' or add --break-system-packages (no venv by design)."
    }
    exit 3
}
Write-Host "     ok"

Write-Host "2/2  doctor --fix (winget Gyan.FFmpeg when missing; prompts before running) ..."
& $pythonExe -m camstream doctor --fix --yes
$doctorRc = $LASTEXITCODE

$userScripts = Join-Path $env:APPDATA "Python\Scripts"
if (Test-Path $userScripts) {
    Write-Host "tip: add '$userScripts' to PATH so 'camstream' can be called directly"
}
Write-Host "done — verify with: py -m camstream doctor"
exit $doctorRc
