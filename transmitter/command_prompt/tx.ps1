param(
    [switch]$List,
    [string]$Camera = "0",
    [ValidateSet("lowlatency","hq","lr")]
    [string]$Profile = "lowlatency",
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

function Stop-WithError([string]$Message, [int]$Code = 2) {
    [Console]::Error.WriteLine($Message)
    exit $Code
}

function Resolve-Ffmpeg {
    $command = Get-Command ffmpeg -ErrorAction SilentlyContinue
    if ($command) { return $command.Source }
    $searchRoot = Join-Path $env:LOCALAPPDATA "Microsoft\WinGet\Packages"
    $candidate = Get-ChildItem $searchRoot -Recurse -Filter ffmpeg.exe -ErrorAction SilentlyContinue |
        Where-Object { $_.FullName -like "*Gyan.FFmpeg*" } |
        Select-Object -First 1
    if ($candidate) { return $candidate.FullName }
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
    if ($colon -gt 0 -and $Value.IndexOf(':') -eq $colon) {
        $hostValue = $Value.Substring(0, $colon)
        $portValue = [int]$Value.Substring($colon + 1)
    }
    if ([string]::IsNullOrWhiteSpace($hostValue)) {
        throw "Alamat tujuan tidak valid: '$Value'."
    }
    if ($portValue -lt 1 -or $portValue -gt 65535) {
        throw "Port tujuan tidak valid: $portValue."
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

$cameras = @(Get-DshowCameras)

if ($List) {
    if ($cameras.Count -eq 0) {
        Write-Output "Tidak ada kamera DSHOW terdeteksi."
    } else {
        for ($i = 0; $i -lt $cameras.Count; $i++) {
            Write-Output ("{0}: {1}" -f $i, $cameras[$i])
        }
    }
    exit 0
}

$destValues = @(Split-Destinations $Dest)
if ($Broadcast -and $destValues.Count -gt 0) {
    Stop-WithError "-Broadcast dan -Dest tidak boleh dipakai bersamaan."
}
if (-not $Broadcast -and $destValues.Count -eq 0) {
    Stop-WithError "-Dest wajib diisi, atau gunakan -Broadcast."
}

if ($Broadcast) {
    if ([string]::IsNullOrWhiteSpace($BroadcastAddress)) {
        try {
            $BroadcastAddress = Get-BroadcastAddress $Adapter
        } catch {
            Stop-WithError $_.Exception.Message
        }
    }
    $outputArgs = @(
        "-f","mpegts",
        "udp://${BroadcastAddress}:${Port}?pkt_size=1316&broadcast=1"
    )
} else {
    $endpoints = New-Object System.Collections.Generic.List[object]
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
if ($Camera -match '^\d+$') {
    $index = [int]$Camera
    if ($index -ge 0 -and $index -lt $cameras.Count) {
        $cameraName = $cameras[$index]
    } else {
        Stop-WithError "Indeks kamera '$Camera' tidak ditemukan."
    }
}

switch ($Profile) {
    "hq" {
        $width = 1920; $height = 1080; $profileBitrate = 8000
        $captureWidth = 1280; $captureHeight = 720
    }
    "lr" {
        $width = 640; $height = 360; $profileBitrate = 1000
        $captureWidth = 640; $captureHeight = 480
    }
    default {
        $width = 1280; $height = 720; $profileBitrate = 3000
        $captureWidth = 1280; $captureHeight = 720
    }
}

$scaleArgs = @()
if ($captureWidth -ne $width -or $captureHeight -ne $height) {
    $scaleArgs = @("-vf", "scale=${width}:${height}")
}

$kbps = if ($Bitrate -gt 0) { $Bitrate } else { $profileBitrate }
$gopValue = if ($Gop -gt 0) { $Gop } else { 30 }
$bitrateText = "{0}k" -f $kbps
$bufsizeText = "{0}k" -f [Math]::Max([int]($kbps / 3), 1)

if (-not $Broadcast -and $endpoints.Count -gt 1 -and ($kbps * $endpoints.Count) -gt 24000) {
    Write-Warning ("Total bitrate {0} kbps melebihi 24 Mbps; hasil bisa loss." -f ($kbps * $endpoints.Count))
}

$ffmpegArgs = @(
    "-hide_banner","-loglevel","warning",
    "-f","dshow","-framerate","30","-video_size","${captureWidth}x${captureHeight}",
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
    Write-Output $display
    exit 0
}

& $FfmpegExe @ffmpegArgs
exit $LASTEXITCODE
