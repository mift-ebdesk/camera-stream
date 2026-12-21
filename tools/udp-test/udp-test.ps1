param(
    [ValidateSet("send","recv")]
    [string]$Mode = "send",
    [string]$Peer = "",
    [string]$Bind = "0.0.0.0",
    [int]$Port = 1234,
    [double]$Mbps = 8,
    [int]$Seconds = 15,
    [int]$Payload = 1316
)

$ErrorActionPreference = "Stop"
$ConfigLoader = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot "..\..\tools\config\load.ps1"))
. $ConfigLoader
try {
    $Bind = Resolve-CredentialValue -Value $Bind
    if ($Mode -eq "send") {
        if ([string]::IsNullOrWhiteSpace($Peer)) {
            $Peer = Resolve-CredentialValue -Value "" -DefaultKey "RX_HOST"
        } else {
            $Peer = Resolve-CredentialValue -Value $Peer
        }
    }
} catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 2
}
if ([string]::IsNullOrWhiteSpace($Bind)) { throw "-Bind must not be empty" }
if ($Payload -lt 20) { throw "-Payload harus minimal 20" }

$magic = [Text.Encoding]::ASCII.GetBytes("VDLT")

function ConvertTo-UdpHeader([uint32]$Sequence, [uint64]$TimestampMs, [uint32]$PayloadLength) {
    $header = New-Object byte[] 20
    [Array]::Copy($magic, 0, $header, 0, 4)
    [Array]::Copy([BitConverter]::GetBytes($Sequence), 0, $header, 4, 4)
    [Array]::Copy([BitConverter]::GetBytes($TimestampMs), 0, $header, 8, 8)
    [Array]::Copy([BitConverter]::GetBytes($PayloadLength), 0, $header, 16, 4)
    return $header
}

if ($Mode -eq "send") {
    if ([string]::IsNullOrWhiteSpace($Peer)) { throw "-Peer wajib diisi pada mode send" }
    $udp = New-Object Net.Sockets.UdpClient
    $udp.Connect([Net.IPAddress]::Parse($Peer), $Port)
    $packet = New-Object byte[] $Payload
    $sequence = [uint32]0
    $bytesSent = [uint64]0
    $stopwatch = [Diagnostics.Stopwatch]::StartNew()
    $intervalMs = ($Payload * 8.0 / ($Mbps * 1000000.0)) * 1000.0
    $nextMs = 0.0
    $lastStatus = 0.0

    while ($stopwatch.ElapsedMilliseconds -lt ($Seconds * 1000)) {
        if ($stopwatch.Elapsed.TotalMilliseconds -lt $nextMs) {
            $remaining = $nextMs - $stopwatch.Elapsed.TotalMilliseconds
            if ($remaining -gt 2.0) {
                Start-Sleep -Milliseconds ([Math]::Floor($remaining - 1.0))
            } else {
                [Threading.Thread]::SpinWait(100)
            }
            continue
        }
        $timestampMs = [uint64][DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()
        $header = ConvertTo-UdpHeader -Sequence $sequence -TimestampMs $timestampMs -PayloadLength ([uint32]$Payload)
        [Array]::Copy($header, 0, $packet, 0, 20)
        [void]$udp.Send($packet, $packet.Length)
        $sequence++
        $bytesSent += $Payload
        $nextMs += $intervalMs

        if ($stopwatch.Elapsed.TotalMilliseconds -ge ($lastStatus + 1000.0)) {
            $elapsedSeconds = [Math]::Max($stopwatch.Elapsed.TotalSeconds, 0.001)
            $mbpsNow = $bytesSent * 8.0 / $elapsedSeconds / 1000000.0
            Write-Output ("send: packets={0} bytes={1} mbps={2:N2}" -f $sequence, $bytesSent, $mbpsNow)
            $lastStatus = $stopwatch.Elapsed.TotalMilliseconds
        }
    }
    $udp.Close()
    $elapsedSeconds = [Math]::Max($stopwatch.Elapsed.TotalSeconds, 0.001)
    Write-Output ("send summary: packets={0} bytes={1} duration={2:N2}s mbps={3:N2}" -f `
        $sequence, $bytesSent, $elapsedSeconds, ($bytesSent * 8.0 / $elapsedSeconds / 1000000.0))
}
else {
    $udp = New-Object Net.Sockets.UdpClient
    $udp.Client.SetSocketOption([Net.Sockets.SocketOptionLevel]::Socket, [Net.Sockets.SocketOptionName]::ReuseAddress, $true)
    $udp.Client.Bind((New-Object Net.IPEndPoint([Net.IPAddress]::Parse($Bind), $Port)))
    $udp.Client.ReceiveTimeout = 250
    $remote = New-Object Net.IPEndPoint([Net.IPAddress]::Any, 0)
    $stopwatch = [Diagnostics.Stopwatch]::StartNew()
    $packets = 0
    $bytes = [uint64]0
    $lastPackets = 0
    $lastBytes = [uint64]0
    $lastStatus = 0.0
    $seen = New-Object 'System.Collections.Generic.HashSet[uint32]'
    $minimum = [Nullable[uint32]]$null
    $maximum = [Nullable[uint32]]$null

    while ($stopwatch.ElapsedMilliseconds -lt ($Seconds * 1000)) {
        try {
            $remote = New-Object Net.IPEndPoint([Net.IPAddress]::Any, 0)
            $data = $udp.Receive([ref]$remote)
            if ($data.Length -ge 20 -and [Text.Encoding]::ASCII.GetString($data, 0, 4) -eq "VDLT") {
                $sequence = [BitConverter]::ToUInt32($data, 4)
                [void]$seen.Add($sequence)
                $packets++
                $bytes += $data.Length
                if (-not $minimum.HasValue -or $sequence -lt $minimum.Value) { $minimum = $sequence }
                if (-not $maximum.HasValue -or $sequence -gt $maximum.Value) { $maximum = $sequence }
            }
        } catch [Net.Sockets.SocketException] {}

        if ($stopwatch.Elapsed.TotalMilliseconds -ge ($lastStatus + 1000.0)) {
            $intervalBytes = [double]($bytes - $lastBytes)
            $loss = 0.0
            if ($minimum.HasValue) {
                $expected = [uint64]($maximum.Value - $minimum.Value + 1)
                $loss = ($expected - [uint64]$seen.Count) * 100.0 / $expected
            }
            $intervalSeconds = [Math]::Max(($stopwatch.Elapsed.TotalMilliseconds - $lastStatus) / 1000.0, 0.001)
            Write-Output ("recv: packets={0} (+{1}) bytes={2} mbps={3:N2} loss={4:N2}%" -f `
                $packets, ($packets - $lastPackets), $bytes, ($intervalBytes * 8.0 / $intervalSeconds / 1000000.0), $loss)
            $lastStatus = $stopwatch.Elapsed.TotalMilliseconds
            $lastPackets = $packets
            $lastBytes = $bytes
        }
    }
    $udp.Close()
    $loss = 0.0
    if ($minimum.HasValue) {
        $expected = [uint64]($maximum.Value - $minimum.Value + 1)
        $loss = ($expected - [uint64]$seen.Count) * 100.0 / $expected
    }
    $elapsedSeconds = [Math]::Max($stopwatch.Elapsed.TotalSeconds, 0.001)
    Write-Output ("recv summary: packets={0} bytes={1} duration={2:N2}s mbps={3:N2} loss={4:N2}%" -f `
        $packets, $bytes, $elapsedSeconds, ($bytes * 8.0 / $elapsedSeconds / 1000000.0), $loss)
}
