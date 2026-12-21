param(
    [string]$Bind = "0.0.0.0",
    [int]$Port = 1234,
    [string]$Record = "",
    [switch]$Fullscreen,
    [switch]$Headless,
    [int]$Probesize = 32,
    [int]$Analyzeduration = 0
)

$ErrorActionPreference = "Stop"
$ScriptDir = $PSScriptRoot
$ModuleRoot = [System.IO.Path]::GetFullPath((Join-Path $ScriptDir "..\..\.."))
$ConfigLoader = [System.IO.Path]::GetFullPath((Join-Path $ModuleRoot "tools\config\load.ps1"))
. $ConfigLoader
try {
    $Bind = Resolve-CredentialValue -Value $Bind
} catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 2
}
if ([string]::IsNullOrWhiteSpace($Bind)) {
    [Console]::Error.WriteLine("-Bind must not be empty.")
    exit 2
}

function Expand-UserPath([string]$Value) {
    $homeDir = if ($HOME) { $HOME } else { $env:USERPROFILE }
    if ($Value -eq "~") { return $homeDir }
    if ($Value.StartsWith("~/") -or $Value.StartsWith("~\")) {
        return (Join-Path $homeDir $Value.Substring(2))
    }
    return $Value
}

function Resolve-RecordDir {
    $value = $env:CAMERA_STREAMER_RECORD_DIR
    if ([string]::IsNullOrWhiteSpace($value)) {
        return [System.IO.Path]::GetFullPath((Join-Path $ScriptDir "..\record"))
    }
    $value = Expand-UserPath $value
    if (-not [System.IO.Path]::IsPathRooted($value)) {
        $value = Join-Path $ModuleRoot $value
    }
    return [System.IO.Path]::GetFullPath($value)
}

if ($Record) {
    $rawRecord = $Record
    $Record = Expand-UserPath $Record
    $isExplicit = [System.IO.Path]::IsPathRooted($Record)
    if (-not $isExplicit) { $isExplicit = $rawRecord.StartsWith("~") }
    if (-not $isExplicit) { $isExplicit = $Record.Contains("/") -or $Record.Contains("\") }
    if (-not $isExplicit) {
        $recordDir = Resolve-RecordDir
        New-Item -ItemType Directory -Force -Path $recordDir | Out-Null
        $Record = Join-Path $recordDir $Record
    }
}

function Resolve-Tool([string]$Name) {
    $command = Get-Command $Name -ErrorAction SilentlyContinue
    if ($command) { return $command.Source }
    if ($env:LOCALAPPDATA) {
        $searchRoot = Join-Path $env:LOCALAPPDATA "Microsoft\WinGet\Packages"
        $candidate = Get-ChildItem $searchRoot -Recurse -Filter "$Name.exe" -ErrorAction SilentlyContinue |
            Where-Object { $_.FullName -like "*Gyan.FFmpeg*" } |
            Select-Object -First 1
        if ($candidate) { return $candidate.FullName }
    }
    throw "$Name tidak ditemukan di PATH atau paket WinGet."
}

$FfmpegExe = Resolve-Tool "ffmpeg"
$FfplayExe = Resolve-Tool "ffplay"
$inputUrl = "udp://${Bind}:${Port}"
$inputArgs = @(
    "-hide_banner","-loglevel","warning","-fflags","nobuffer","-flags","low_delay",
    "-probesize",$Probesize.ToString(),"-analyzeduration",$Analyzeduration.ToString(),
    "-i",$inputUrl
)
$recordInputArgs = @(
    "-hide_banner","-loglevel","warning","-fflags","nobuffer","-flags","low_delay",
    "-probesize","1048576","-analyzeduration","1000000","-i",$inputUrl
)

if ($Record -and $Headless) {
    $args = $recordInputArgs + @(
        "-map","0:v:0","-c:v","copy",
        "-movflags","+frag_keyframe+empty_moov+default_base_moof",$Record
    )
    & $FfmpegExe @args
    exit $LASTEXITCODE
}

if ($Record) {
    $relayPort = $Port + 1
    $relayUrl = "udp://127.0.0.1:${relayPort}?pkt_size=1316"
    $recordPathArg = '"' + $Record + '"'
    $recordArgs = $recordInputArgs + @(
        "-map","0:v:0","-c:v","copy","-f","mpegts",$relayUrl,
        "-map","0:v:0","-c:v","copy",
        "-movflags","+frag_keyframe+empty_moov+default_base_moof",$recordPathArg
    )
    $ffmpegProcess = Start-Process -FilePath $FfmpegExe -ArgumentList $recordArgs -PassThru -WindowStyle Normal
    Start-Sleep -Milliseconds 500
    $ffplayArgs = @(
        "-hide_banner","-loglevel","warning","-fflags","nobuffer","-flags","low_delay",
        "-framedrop","-probesize",$Probesize.ToString(),
        "-analyzeduration",$Analyzeduration.ToString()
    )
    if ($Fullscreen) { $ffplayArgs += "-fs" }
    $ffplayArgs += @("-i",$relayUrl)
    $ffplayProcess = Start-Process -FilePath $FfplayExe -ArgumentList $ffplayArgs -PassThru

    try {
        while (-not $ffmpegProcess.HasExited -and -not $ffplayProcess.HasExited) {
            Start-Sleep -Milliseconds 250
        }
    } finally {
        if (-not $ffmpegProcess.HasExited) { Stop-Process -Id $ffmpegProcess.Id -Force }
        if (-not $ffplayProcess.HasExited) { Stop-Process -Id $ffplayProcess.Id -Force }
    }
    exit $(if ($ffmpegProcess.ExitCode -ne 0) { $ffmpegProcess.ExitCode } elseif ($ffplayProcess.ExitCode -ne 0) { $ffplayProcess.ExitCode } else { 0 })
}

if ($Headless) {
    $args = $inputArgs + @("-map","0:v:0","-f","null","-","-stats")
    & $FfmpegExe @args
    exit $LASTEXITCODE
}

$args = @(
    "-hide_banner","-loglevel","warning","-fflags","nobuffer","-flags","low_delay",
    "-framedrop","-probesize",$Probesize.ToString(),
    "-analyzeduration",$Analyzeduration.ToString()
)
if ($Fullscreen) { $args += "-fs" }
$args += @("-i",$inputUrl)
& $FfplayExe @args
exit $LASTEXITCODE
