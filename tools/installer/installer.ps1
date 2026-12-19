param(
    [switch]$Install,
    [switch]$Force,
    [switch]$WhatIf,
    [switch]$Help
)

$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path

$Pinned = [ordered]@{
    "av"            = "19.0.2"
    "numpy"         = "2.4.6"
    "opencv-python" = "5.0.0.93"
}

$Ranges = [ordered]@{
    "av"            = @{ Min = "19.0.2"; MaxExclusive = "20" }
    "numpy"         = @{ Min = "2.0"; MaxExclusive = $null }
    "opencv-python" = @{ Min = "4.9"; MaxExclusive = $null }
}

function Show-Help {
    Write-Host @"
Installer dependensi VDLINK-stream (Windows)

Pemakaian:
  installer.cmd                     Cek status dependensi (tanpa mengubah apa pun)
  installer.cmd -Install            Pasang FFmpeg dan paket pip yang kurang
  installer.cmd -Install -WhatIf    Cetak rencana pemasangan tanpa menjalankan

Opsi:
  -Install   Pasang FFmpeg dan paket pip yang hilang atau di luar range.
  -Force     Paksa semua paket pip ke versi exact proyek.
  -WhatIf    Hanya cetak rencana; tidak mengubah sistem. Tidak butuh admin.
  -Help      Tampilkan bantuan ini.

Cek memakai range kompatibel; install memakai versi exact proyek.
Python tidak dipasang otomatis; hanya dilaporkan.
"@
}

if ($Help) {
    Show-Help
    exit 0
}

function Find-Tool($name) {
    $cmd = Get-Command $name -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $root = Join-Path $env:LOCALAPPDATA "Microsoft\WinGet\Packages"
    if (Test-Path $root) {
        $hit = Get-ChildItem -Path $root -Recurse -Filter "$name.exe" -ErrorAction SilentlyContinue |
            Select-Object -First 1
        if ($hit) { return $hit.FullName }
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

function Print-Row($name, $status, $detail) {
    Write-Host ("  {0,-16} {1,-8} {2}" -f $name, $status, $detail)
}

function ConvertTo-Version($text) {
    if ($text -match '^\d+$') { return [version]($text + ".0") }
    return [version]$text
}

function Test-InRange($version, $min, $maxExclusive) {
    if (-not $version) { return $false }
    try {
        $v = ConvertTo-Version $version
        if ($min -and ($v -lt (ConvertTo-Version $min))) { return $false }
        if ($maxExclusive -and ($v -ge (ConvertTo-Version $maxExclusive))) { return $false }
        return $true
    } catch {
        return $false
    }
}

function Format-Range($range) {
    if ($range.MaxExclusive) { return (">={0}, <{1}" -f $range.Min, $range.MaxExclusive) }
    return (">={0}" -f $range.Min)
}

function Install-PipPackages($exe, [string[]]$pkgs) {
    if (-not $exe) {
        Write-Host "Python tidak ditemukan; pemasangan paket pip dilewati."
        return
    }
    Write-Host ("Memasang paket pip: {0}" -f ($pkgs -join " "))
    $base = @("-m", "pip", "install", "--upgrade", "--no-input")
    & $exe @($base + $pkgs)
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Percobaan pertama gagal; ulangi dengan --user ..."
        & $exe @($base + @("--user") + $pkgs)
    }
}

$pythonExe = Get-PythonExe
$pythonVersion = Get-PythonVersion $pythonExe
$ffmpeg = Find-Tool "ffmpeg"
$ffplay = Find-Tool "ffplay"

$pipVersions = @{}
foreach ($pkg in $Pinned.Keys) {
    $pipVersions[$pkg] = Get-PipVersion $pythonExe $pkg
}

$pyOk = $false
if ($pythonVersion) {
    try { if ([version]$pythonVersion -ge [version]"3.10") { $pyOk = $true } } catch { }
}

$needFfmpeg = (-not $ffmpeg) -or (-not $ffplay)
$pipTargets = @()
foreach ($pkg in $Pinned.Keys) {
    $want = $Pinned[$pkg]
    $have = $pipVersions[$pkg]
    $rng = $Ranges[$pkg]
    $inRange = Test-InRange $have $rng.Min $rng.MaxExclusive
    if ($Force -or (-not $have) -or (-not $inRange)) {
        $pipTargets += ("{0}=={1}" -f $pkg, $want)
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
        Write-Host ("  py -m pip install --upgrade {0}" -f ($pipTargets -join " "))
    } else {
        Write-Host "  Paket pip: sudah dalam range, tidak ada aksi."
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
        Install-PipPackages $pythonExe $pipTargets
        foreach ($pkg in $Pinned.Keys) {
            $pipVersions[$pkg] = Get-PipVersion $pythonExe $pkg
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
    Print-Row "Python" "MISSING" "py/python tidak ditemukan (butuh 3.10+)"
    $failed = $true
} elseif ($pyOk) {
    Print-Row "Python" "OK" $pythonVersion
} else {
    Print-Row "Python" "BEDA" ("versi {0} (butuh 3.10+)" -f $pythonVersion)
    $failed = $true
}

if ($ffmpeg) {
    Print-Row "ffmpeg" "OK" $ffmpeg
} else {
    Print-Row "ffmpeg" "MISSING" "pasang dengan -Install atau winget Gyan.FFmpeg"
    $failed = $true
}

if ($ffplay) {
    Print-Row "ffplay" "OK" $ffplay
} else {
    Print-Row "ffplay" "MISSING" "ikut paket Gyan.FFmpeg"
    $failed = $true
}

foreach ($pkg in $Pinned.Keys) {
    $have = $pipVersions[$pkg]
    $rng = $Ranges[$pkg]
    $rangeText = Format-Range $rng
    if (-not $have) {
        Print-Row $pkg "MISSING" ("belum terpasang (butuh {0})" -f $rangeText)
        $failed = $true
    } elseif (Test-InRange $have $rng.Min $rng.MaxExclusive) {
        Print-Row $pkg "OK" $have
    } else {
        Print-Row $pkg "BEDA" ("versi {0} (butuh {1})" -f $have, $rangeText)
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
