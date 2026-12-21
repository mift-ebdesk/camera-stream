param(
    [string]$Camera = "0",
    [string]$Profile = "",
    [string[]]$Dest = @(),
    [string]$Adapter = "Ethernet",
    [string]$BroadcastAddress = "",
    [switch]$Broadcast,
    [int]$Port = 1234,
    [int]$Bitrate = 0,
    [int]$Gop = 0,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"

$ConfigLoader = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot "..\..\..\tools\config\load.ps1"))
. $ConfigLoader

function Stop-WithError([string]$Message, [int]$Code = 2) {
    [Console]::Error.WriteLine($Message)
    exit $Code
}

if ($Port -lt 1 -or $Port -gt 65535) {
    Stop-WithError "Invalid port '$Port'; expected a number from 1 to 65535."
}

function Resolve-Ffmpeg {
    $command = Get-Command ffmpeg -ErrorAction SilentlyContinue
    if ($command) { return $command.Source }
    if ($env:LOCALAPPDATA) {
        $searchRoot = Join-Path $env:LOCALAPPDATA "Microsoft\WinGet\Packages"
        $candidate = Get-ChildItem $searchRoot -Recurse -Filter ffmpeg.exe -ErrorAction SilentlyContinue |
            Where-Object { $_.FullName -like "*Gyan.FFmpeg*" } |
            Select-Object -First 1
        if ($candidate) { return $candidate.FullName }
    }
    throw "FFmpeg tidak ditemukan di PATH atau paket WinGet."
}

$FfmpegExe = Resolve-Ffmpeg

function Get-BroadcastAddress([string]$AdapterName) {
    $addresses = @(Get-NetIPAddress -InterfaceAlias $AdapterName -AddressFamily IPv4 -ErrorAction Stop |
        Where-Object { $_.IPAddress -notlike '169.254.*' })
    if ($addresses.Count -eq 0) {
        throw "Tidak ada alamat IPv4 pada adapter '$AdapterName'."
    }
    $address = $addresses[0]
    $prefix = [int]$address.PrefixLength
    if ($prefix -lt 0 -or $prefix -gt 32) {
        throw "PrefixLength pada adapter '$AdapterName' tidak valid."
    }
    $ipBytes = ([System.Net.IPAddress]::Parse($address.IPAddress)).GetAddressBytes()
    $maskBytes = New-Object byte[] 4
    for ($i = 0; $i -lt 4; $i++) {
        $bits = [Math]::Min([Math]::Max($prefix - ($i * 8), 0), 8)
        $maskBytes[$i] = [byte](((0xFF -shl (8 - $bits)) -band 0xFF))
    }
    $broadcastBytes = New-Object byte[] 4
    for ($i = 0; $i -lt 4; $i++) {
        $broadcastBytes[$i] = [byte]($ipBytes[$i] -bor ($maskBytes[$i] -bxor 0xFF))
    }
    return ([System.Net.IPAddress]::new($broadcastBytes)).ToString()
}

function Split-Destinations([string[]]$Values) {
    $result = New-Object System.Collections.Generic.List[string]
    foreach ($value in $Values) {
        foreach ($part in ($value -split ',')) {
            $trimmed = $part.Trim()
            if ($trimmed) { $result.Add($trimmed) }
        }
    }
    return $result.ToArray()
}

function Convert-Endpoint([string]$Value, [int]$DefaultPort) {
    $hostValue = $Value
    $portValue = $DefaultPort
    $colon = $Value.LastIndexOf(':')
    if ($colon -ge 0) {
        if ($Value.IndexOf(':') -ne $colon) {
            throw "Invalid destination '$Value'."
        }
        $hostValue = $Value.Substring(0, $colon)
        $portText = $Value.Substring($colon + 1)
        $portValue = 0
        if ($portText -notmatch '\A[0-9]+\z' -or -not [int]::TryParse($portText, [ref]$portValue)) {
            throw "Invalid destination port in '$Value'."
        }
    }
    if ([string]::IsNullOrWhiteSpace($hostValue)) {
        throw "Invalid destination '$Value'."
    }
    if ($portValue -lt 1 -or $portValue -gt 65535) {
        throw "Invalid destination port in '$Value'."
    }
    return [pscustomobject]@{ Host = $hostValue; Port = $portValue }
}

function Get-DshowCameras {
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $FfmpegExe
    $psi.Arguments = "-hide_banner -list_devices true -f dshow -i dummy"
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.UseShellExecute = $false
    $process = [System.Diagnostics.Process]::Start($psi)
    $stdout = $process.StandardOutput.ReadToEnd()
    $stderr = $process.StandardError.ReadToEnd()
    $process.WaitForExit()

    $cameras = New-Object System.Collections.Generic.List[string]
    $matches = [regex]::Matches($stderr, '"([^"]+)"\s+\(video\)')
    foreach ($match in $matches) {
        $cameras.Add($match.Groups[1].Value)
    }
    return $cameras.ToArray()
}

function Resolve-CameraDevice([string]$Value) {
    if ($Value -match '\A[0-9]+\z') {
        $cameras = @(Get-DshowCameras)
        $index = 0
        if (-not [int]::TryParse($Value, [ref]$index)) {
            Stop-WithError "Camera index '$Value' was not found."
        }
        if ($index -ge 0 -and $index -lt $cameras.Count) {
            return $cameras[$index]
        }
        if ($cameras.Count -eq 0) {
            Stop-WithError "Camera index '$Value' was not found; no DSHOW cameras were detected."
        }
        Stop-WithError "Camera index '$Value' was not found."
    }
    return $Value
}

$BuiltinProfiles = @{
    "lr" = @{
        CaptureWidth = 640; CaptureHeight = 480
        OutputWidth = 640; OutputHeight = 360
        Fps = 30; BitrateKbps = 1000; Gop = 30
    }
    "hd" = @{
        CaptureWidth = 1280; CaptureHeight = 720
        OutputWidth = 1280; OutputHeight = 720
        Fps = 30; BitrateKbps = 3000; Gop = 30
    }
}

$destValues = @(Split-Destinations $Dest)
if ($Broadcast -and $destValues.Count -gt 0) {
    Stop-WithError "--broadcast and --dest cannot be used together."
}
if (-not $Broadcast -and $destValues.Count -eq 0) {
    try {
        $defaultDest = Resolve-CredentialValue -Value "" -DefaultKey "RX_HOST"
    } catch {
        Stop-WithError $_.Exception.Message
    }
    if ($defaultDest) { $destValues = @($defaultDest) }
}
if (-not $Broadcast -and $destValues.Count -eq 0) {
    Stop-WithError "--dest is required, or use --broadcast."
}
if ($destValues.Count -gt 0) {
    try {
        $destValues = @($destValues | ForEach-Object { Resolve-CredentialEndpoint -Value $_ })
    } catch {
        Stop-WithError $_.Exception.Message
    }
}

$broadcastValue = $BroadcastAddress
if ($PSBoundParameters.ContainsKey("BroadcastAddress") -and [string]::IsNullOrWhiteSpace($broadcastValue)) {
    Stop-WithError "--broadcast-address must not be empty."
}
if (-not [string]::IsNullOrWhiteSpace($broadcastValue)) {
    try {
        $broadcastValue = Resolve-CredentialValue -Value $broadcastValue
    } catch {
        Stop-WithError $_.Exception.Message
    }
    if ([string]::IsNullOrWhiteSpace($broadcastValue)) {
        Stop-WithError "--broadcast-address must not be empty."
    }
}

$endpoints = New-Object System.Collections.Generic.List[object]
if ($Broadcast) {
    if ([string]::IsNullOrWhiteSpace($broadcastValue)) {
        try {
            $credentialBroadcast = Resolve-CredentialValue -Value "" -DefaultKey "BROADCAST_ADDRESS"
        } catch {
            Stop-WithError $_.Exception.Message
        }
        if ($credentialBroadcast) {
            $broadcastValue = $credentialBroadcast
        } else {
            try {
                $broadcastValue = Get-BroadcastAddress $Adapter
            } catch {
                Stop-WithError $_.Exception.Message
            }
        }
    }
    $BroadcastAddress = $broadcastValue
    $outputArgs = @(
        "-f","mpegts",
        "udp://${BroadcastAddress}:${Port}?pkt_size=1316&broadcast=1"
    )
} else {
    foreach ($value in $destValues) {
        try {
            $endpoints.Add((Convert-Endpoint $value $Port))
        } catch {
            Stop-WithError $_.Exception.Message
        }
    }
    if ($endpoints.Count -eq 1) {
        $endpoint = $endpoints[0]
        $outputArgs = @(
            "-f","mpegts",
            ("udp://{0}:{1}?pkt_size=1316" -f $endpoint.Host, $endpoint.Port)
        )
    } else {
        $specs = foreach ($endpoint in $endpoints) {
            "[f=mpegts]udp://{0}:{1}?pkt_size=1316" -f $endpoint.Host, $endpoint.Port
        }
        $outputArgs = @("-f","tee",($specs -join "|"))
    }
}

$cameraName = $Camera
$profileName = ""
if (Test-CameraConfig -Name $Camera) {
    try {
        $settings = Get-CameraProfile -Camera $Camera -Profile $Profile -Platform "windows"
    } catch {
        Stop-WithError $_.Exception.Message
    }
    $profileName = $settings.Profile
    $cameraName = $settings.Device
    $captureWidth = $settings.CaptureWidth
    $captureHeight = $settings.CaptureHeight
    $width = $settings.OutputWidth
    $height = $settings.OutputHeight
    $fps = $settings.Fps
    $profileBitrate = $settings.BitrateKbps
    $profileGop = $settings.Gop
} else {
    $profileName = if ([string]::IsNullOrWhiteSpace($Profile)) { "hd" } else { $Profile.Trim() }
    if (-not (@($BuiltinProfiles.Keys) -ccontains $profileName)) {
        $available = ($BuiltinProfiles.Keys | Sort-Object) -join ", "
        Stop-WithError ("Profile '{0}' requires a camera profile JSON. Built-in profiles without one: {1}. Run tools/camera to create a camera profile." -f $profileName, $available)
    }
    $cameraName = Resolve-CameraDevice $Camera
    $builtin = $BuiltinProfiles[$profileName]
    $captureWidth = $builtin.CaptureWidth
    $captureHeight = $builtin.CaptureHeight
    $width = $builtin.OutputWidth
    $height = $builtin.OutputHeight
    $fps = $builtin.Fps
    $profileBitrate = $builtin.BitrateKbps
    $profileGop = $builtin.Gop
}

$scaleArgs = @()
if ($captureWidth -ne $width -or $captureHeight -ne $height) {
    $scaleArgs = @("-vf", "scale=${width}:${height}")
}

$kbps = if ($Bitrate -gt 0) { $Bitrate } else { $profileBitrate }
$gopValue = if ($Gop -gt 0) { $Gop } else { $profileGop }
$bitrateText = "{0}k" -f $kbps
$bufsizeText = "{0}k" -f [Math]::Max([int]($kbps / 3), 1)
$destinationCount = if ($Broadcast) { 1 } else { $endpoints.Count }
if (($kbps * $destinationCount) -gt 24000) {
    Write-Warning ("Total bitrate {0} kbps exceeds 24 Mbps; expect packet loss." -f ($kbps * $destinationCount))
}

$ffmpegArgs = @(
    "-hide_banner","-loglevel","warning",
    "-f","dshow","-framerate",$fps.ToString(),"-video_size","${captureWidth}x${captureHeight}",
    "-i","video=$cameraName",
    "-c:v","libx264","-preset","veryfast","-tune","zerolatency",
    "-pix_fmt","yuv420p","-b:v",$bitrateText,"-maxrate",$bitrateText,
    "-bufsize",$bufsizeText,"-g",$gopValue.ToString(),"-sc_threshold","0",
    "-bf","0","-an","-map","0:v:0"
) + $scaleArgs + $outputArgs

if ($DryRun) {
    $display = "ffmpeg " + (($ffmpegArgs | ForEach-Object {
        if ($_ -match '[\s"]') { '"' + ($_ -replace '"','\"') + '"' } else { $_ }
    }) -join " ")
    Write-Output ("camera={0} profile={1} capture={2}x{3} output={4}x{5}@{6} bitrate={7}kbps gop={8}" -f $cameraName, $profileName, $captureWidth, $captureHeight, $width, $height, $fps, $kbps, $gopValue)
    Write-Output $display
    exit 0
}

& $FfmpegExe @ffmpegArgs
exit $LASTEXITCODE
