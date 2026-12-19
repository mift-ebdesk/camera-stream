$ErrorActionPreference = "Stop"
$pythonScript = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot "..\program\python\relay.py"))

$pythonLauncher = Get-Command "py.exe" -ErrorAction SilentlyContinue
if ($pythonLauncher) {
    & $pythonLauncher.Source -3 $pythonScript @args
    exit $LASTEXITCODE
}

$python = Get-Command "python.exe" -ErrorAction SilentlyContinue
if (-not $python) {
    [Console]::Error.WriteLine("Python 3 tidak ditemukan. Pasang Python 3.10+ atau tambahkan py.exe ke PATH.")
    exit 2
}

& $python.Source $pythonScript @args
exit $LASTEXITCODE
