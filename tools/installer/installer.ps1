param(
    [switch]$Install,
    [switch]$Force,
    [switch]$WhatIf,
    [switch]$Help
)

$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RequirementsFile = Join-Path $ScriptDir "requirements.txt"

if (-not (Test-Path -LiteralPath $RequirementsFile)) {
    Write-Error "requirements.txt tidak ditemukan di $ScriptDir"
    exit 2
}

function Show-Help {
    Write-Host @"
Installer dependensi VDLINK-stream (Windows)

Pemakaian:
  installer.cmd                     Cek status dependensi (tanpa mengubah apa pun)
  installer.cmd -Install            Pasang FFmpeg dan paket pip yang kurang
  installer.cmd -Install -WhatIf    Cetak rencana pemasangan tanpa menjalankan

Opsi:
  -Install   Pasang FFmpeg dan paket pip yang belum memenuhi requirements.txt.
  -Force     Paksa pasang ulang paket pip walau sudah dalam range.
  -WhatIf    Hanya cetak rencana; tidak mengubah sistem. Tidak butuh admin.
  -Help      Tampilkan bantuan ini.

Daftar paket dan range dibaca dari requirements.txt di folder ini.
Versi exact yang sudah diuji dicatat sebagai komentar di file tersebut.
Python tidak dipasang otomatis; hanya dilaporkan.
"@
}

if ($Help) {
    Show-Help
    exit 0
}

function Read-Requirements([string]$Path) {
    $items = @()
    foreach ($raw in Get-Content -LiteralPath $Path) {
        $line = $raw.Trim()
        if (-not $line -or $line.StartsWith("#")) { continue }
        if ($line -match '^([A-Za-z0-9_.-]+)\s*(.*)$') {
            $items += [pscustomobject]@{
                Name = $Matches[1]
                Spec = $Matches[2].Trim()
            }
        } else {
            throw "Baris requirements tidak dikenal: $raw"
        }
    }
    return $items
}

$Requirements = @(Read-Requirements $RequirementsFile)
if ($Requirements.Count -eq 0) {
    Write-Error "requirements.txt tidak berisi paket."
    exit 2
}

function Find-Tool($name) {
    $cmd = Get-Command $name -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    if ($env:LOCALAPPDATA) {
        $root = Join-Path $env:LOCALAPPDATA "Microsoft\WinGet\Packages"
        if (Test-Path $root) {
            $hit = Get-ChildItem -Path $root -Recurse -Filter "$name.exe" -ErrorAction SilentlyContinue |
                Select-Object -First 1
            if ($hit) { return $hit.FullName }
        }
    }
    return $null
}

function Get-PythonExe {
    $py = Get-Command py -ErrorAction SilentlyContinue
    if ($py) { return $py.Source }
    $python = Get-Command python -ErrorAction SilentlyContinue
    if ($python) { return $python.Source }
    return $null
}

function Get-PythonVersion($exe) {
    if (-not $exe) { return $null }
    try {
        $v = & $exe -c "import sys; print('%d.%d.%d' % sys.version_info[:3])" 2>$null
        if ($LASTEXITCODE -eq 0 -and $v) { return ($v | Select-Object -First 1).Trim() }
    } catch { }
    return $null
}

function Get-PipVersion($exe, $pkg) {
    if (-not $exe) { return $null }
    try {
        $out = & $exe -m pip show $pkg 2>$null
        if ($LASTEXITCODE -ne 0) { return $null }
        $line = $out | Where-Object { $_ -match '^Version:\s*(.+)$' } | Select-Object -First 1
        if ($line) { return (($line -split ':', 2)[1]).Trim() }
    } catch { }
    return $null
}

function Convert-ToVersion($text) {
    if ($text -match '^\d+$') { $text = $text + ".0" }
    try { return [version]$text } catch { return $null }
}

function Test-VersionSpec($version, $spec) {
    if (-not $version) { return $false }
    $v = Convert-ToVersion $version
    if (-not $v) { return $false }
    foreach ($part in ($spec -split ',')) {
        $clause = $part.Trim()
        if (-not $clause) { continue }
        if ($clause -notmatch '^(==|>=|<=|>|<)\s*(\d+(?:\.\d+)*)$') { return $false }
        $op = $Matches[1]
        $target = Convert-ToVersion $Matches[2]
        if (-not $target) { return $false }
        switch ($op) {
            '==' { if ($v -ne $target) { return $false } }
            '>=' { if ($v -lt $target) { return $false } }
            '<=' { if ($v -gt $target) { return $false } }
            '>'  { if ($v -le $target) { return $false } }
            '<'  { if ($v -ge $target) { return $false } }
        }
    }
    return $true
}

function Install-PipPackages($exe, [string]$reqFile, [bool]$force) {
    if (-not $exe) {
        Write-Host "Python tidak ditemukan; pemasangan paket pip dilewati."
        return
    }
    $base = @("-m", "pip", "install", "--upgrade", "--no-input")
    if ($force) { $base += "--force-reinstall" }
    $base += @("-r", $reqFile)
    & $exe @base
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Percobaan pertama gagal; ulangi dengan --user ..."
        & $exe @($base + @("--user"))
    }
}

$pythonExe = Get-PythonExe
$pythonVersion = Get-PythonVersion $pythonExe
$ffmpeg = Find-Tool "ffmpeg"
$ffplay = Find-Tool "ffplay"

$pipVersions = @{}
foreach ($req in $Requirements) {
    $pipVersions[$req.Name] = Get-PipVersion $pythonExe $req.Name
}

$pyOk = $false
if ($pythonVersion) {
    try { if ([version]$pythonVersion -ge [version]"3.10") { $pyOk = $true } } catch { }
}

$needFfmpeg = (-not $ffmpeg) -or (-not $ffplay)
$pipTargets = @()
foreach ($req in $Requirements) {
    $have = $pipVersions[$req.Name]
    if ($Force -or (-not $have) -or (-not (Test-VersionSpec $have $req.Spec))) {
        $pipTargets += $req.Name
    }
}

if ($WhatIf) {
    Write-Host "RENCANA PEMASANGAN (tidak ada perubahan)"
    if ($needFfmpeg) {
        Write-Host "  winget install --id Gyan.FFmpeg -e --accept-source-agreements --accept-package-agreements"
    } else {
        Write-Host "  FFmpeg: sudah terpasang, tidak ada aksi."
    }
    if ($pipTargets.Count -gt 0) {
        $forceArg = if ($Force) { " --force-reinstall" } else { "" }
        Write-Host ("  py -m pip install --upgrade{0} -r {1}" -f $forceArg, $RequirementsFile)
    } else {
        Write-Host "  Paket pip: sudah sesuai requirements.txt, tidak ada aksi."
    }
    Write-Host "  Python: tidak dipasang otomatis."
    exit 0
}

if ($Install) {
    if ($needFfmpeg) {
        $winget = Get-Command winget -ErrorAction SilentlyContinue
        if ($winget) {
            Write-Host "Memasang FFmpeg lewat winget ..."
            & $winget.Source install --id Gyan.FFmpeg -e --accept-source-agreements --accept-package-agreements --silent
            if ($LASTEXITCODE -ne 0) {
                Write-Host ("winget keluar dengan kode {0}; periksa pesan di atas." -f $LASTEXITCODE)
            }
        } else {
            Write-Host "winget tidak ditemukan. Pasang FFmpeg manual: winget install Gyan.FFmpeg"
        }
        $ffmpeg = Find-Tool "ffmpeg"
        $ffplay = Find-Tool "ffplay"
    }

    if ($pipTargets.Count -gt 0) {
        Install-PipPackages $pythonExe $RequirementsFile ([bool]$Force)
        foreach ($req in $Requirements) {
            $pipVersions[$req.Name] = Get-PipVersion $pythonExe $req.Name
        }
    }
}

Write-Host ""
Write-Host "Cek dependensi VDLINK-stream"
Write-Host ("Folder: {0}" -f $ScriptDir)
Write-Host ""
Write-Host "Wajib:"

$failed = $false

if (-not $pythonVersion) {
    Write-Host ("  {0,-16} {1,-8} {2}" -f "Python", "MISSING", "py/python tidak ditemukan (butuh 3.10+)")
    $failed = $true
} elseif ($pyOk) {
    Write-Host ("  {0,-16} {1,-8} {2}" -f "Python", "OK", $pythonVersion)
} else {
    Write-Host ("  {0,-16} {1,-8} {2}" -f "Python", "BEDA", ("versi {0} (butuh 3.10+)" -f $pythonVersion))
    $failed = $true
}

if ($ffmpeg) {
    Write-Host ("  {0,-16} {1,-8} {2}" -f "ffmpeg", "OK", $ffmpeg)
} else {
    Write-Host ("  {0,-16} {1,-8} {2}" -f "ffmpeg", "MISSING", "pasang dengan -Install atau winget Gyan.FFmpeg")
    $failed = $true
}

if ($ffplay) {
    Write-Host ("  {0,-16} {1,-8} {2}" -f "ffplay", "OK", $ffplay)
} else {
    Write-Host ("  {0,-16} {1,-8} {2}" -f "ffplay", "MISSING", "ikut paket Gyan.FFmpeg")
    $failed = $true
}

foreach ($req in $Requirements) {
    $have = $pipVersions[$req.Name]
    $specText = if ($req.Spec) { $req.Spec } else { "versi apa pun" }
    if (-not $have) {
        Write-Host ("  {0,-16} {1,-8} {2}" -f $req.Name, "MISSING", ("belum terpasang (butuh {0})" -f $specText))
        $failed = $true
    } elseif (Test-VersionSpec $have $req.Spec) {
        Write-Host ("  {0,-16} {1,-8} {2}" -f $req.Name, "OK", $have)
    } else {
        Write-Host ("  {0,-16} {1,-8} {2}" -f $req.Name, "BEDA", ("versi {0} (butuh {1})" -f $have, $specText))
        $failed = $true
    }
}

if ($pythonExe -and $pyOk) {
    Write-Host ""
    Write-Host "Verifikasi impor:"
    & $pythonExe -c "import av, numpy, cv2; print('  av', av.__version__); print('  numpy', numpy.__version__); print('  cv2', cv2.__version__)"
    if ($LASTEXITCODE -ne 0) { $failed = $true }
}

Write-Host ""
if ($failed) {
    Write-Host "Status: ADA YANG BELUM SIAP."
    Write-Host "Jalankan: tools\installer\installer.cmd -Install"
    exit 1
}

Write-Host "Status: SEMUA SIAP."
exit 0
