param(
    [string]$Ip = "",
    [string]$Adapter = "Ethernet",
    [string]$Mask = "",
    [switch]$Firewall,
    [switch]$Restore,
    [switch]$WhatIf
)

$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path

function Stop-WithError([string]$Message, [int]$Code = 2) {
    [Console]::Error.WriteLine($Message)
    exit $Code
}

$ConfigLoader = [System.IO.Path]::GetFullPath((Join-Path $ScriptDir "..\..\tools\config\load.ps1"))
. $ConfigLoader
try {
    if (-not [string]::IsNullOrWhiteSpace($Ip)) {
        $Ip = Resolve-CredentialValue -Value $Ip
    }
    $resolvedMask = Resolve-CredentialValue -Value $Mask -DefaultKey "MASK"
    if ($resolvedMask) {
        $Mask = $resolvedMask
    } elseif ([string]::IsNullOrWhiteSpace($Mask)) {
        $Mask = "255.255.255.0"
    }
    $FirewallSubnet = Resolve-CredentialValue -Value "" -DefaultKey "SUBNET"
} catch {
    Stop-WithError $_.Exception.Message
}

function Get-SubnetCidr([string]$Address, [string]$SubnetMask) {
    $ipBytes = [Net.IPAddress]::Parse($Address).GetAddressBytes()
    $maskBytes = [Net.IPAddress]::Parse($SubnetMask).GetAddressBytes()
    $netBytes = New-Object byte[] 4
    for ($i = 0; $i -lt 4; $i++) {
        $netBytes[$i] = [byte]($ipBytes[$i] -band $maskBytes[$i])
    }
    $ones = 0
    foreach ($octet in $maskBytes) {
        for ($bit = 7; $bit -ge 0; $bit--) {
            if (($octet -band (1 -shl $bit)) -ne 0) { $ones++ } else { break }
        }
        if ($octet -ne 255) { break }
    }
    return ("{0}/{1}" -f ([Net.IPAddress]::new($netBytes)).ToString(), $ones)
}

$BackupFile = Join-Path $ScriptDir "setup-ip.backup.json"

function Test-IsAdministrator {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($identity)
    return $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

if ($WhatIf) {
    if ($Restore) {
        Write-Output "RENCANA: adapter '$Adapter' kembali DHCP."
        Write-Output "RENCANA: hapus aturan firewall grup VDLINK."
        exit 0
    }
    if ([string]::IsNullOrWhiteSpace($Ip)) {
        Stop-WithError "-Ip wajib diisi kecuali digunakan dengan -Restore."
    }
    Write-Output "RENCANA: adapter '$Adapter' akan memakai IP statis $Ip/$Mask."
    Write-Output "RENCANA: gateway dan DNS IPv4 akan dikosongkan."
    if ($Firewall) {
        if (-not $FirewallSubnet) { $FirewallSubnet = Get-SubnetCidr $Ip $Mask }
        Write-Output "RENCANA: buat aturan inbound UDP port 1234 dan ICMP Echo dari $FirewallSubnet."
    }
    exit 0
}

if (-not (Test-IsAdministrator)) {
    $argumentList = @(
        "-NoProfile",
        "-ExecutionPolicy", "Bypass",
        "-File", ('"{0}"' -f $MyInvocation.MyCommand.Path),
        "-Adapter", ('"{0}"' -f $Adapter)
    )
    if ($Ip) { $argumentList += @("-Ip", ('"{0}"' -f $Ip)) }
    if ($Mask) { $argumentList += @("-Mask", ('"{0}"' -f $Mask)) }
    if ($Firewall) { $argumentList += "-Firewall" }
    if ($Restore) { $argumentList += "-Restore" }
    Start-Process -FilePath "powershell.exe" -Verb RunAs -ArgumentList $argumentList
    exit $LASTEXITCODE
}

try {
    $adapterObject = Get-NetAdapter -Name $Adapter -ErrorAction Stop
} catch {
    Stop-WithError "Adapter '$Adapter' tidak ditemukan."
}

if ($Restore) {
    try {
        $ipv4AddressesBeforeRestore = @(
            Get-NetIPAddress -InterfaceIndex $adapterObject.ifIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue
        )
        foreach ($address in $ipv4AddressesBeforeRestore) {
            Remove-NetIPAddress -InterfaceIndex $adapterObject.ifIndex -IPAddress $address.IPAddress -Confirm:$false -ErrorAction Stop
        }
        foreach ($route in @(Get-NetRoute -InterfaceIndex $adapterObject.ifIndex -AddressFamily IPv4 -DestinationPrefix "0.0.0.0/0" -ErrorAction SilentlyContinue)) {
            Remove-NetRoute -InterfaceIndex $adapterObject.ifIndex -DestinationPrefix "0.0.0.0/0" -NextHop $route.NextHop -Confirm:$false -ErrorAction SilentlyContinue
        }
        Set-NetIPInterface -InterfaceIndex $adapterObject.ifIndex -Dhcp Enabled -ErrorAction Stop
        Set-DnsClientServerAddress -InterfaceIndex $adapterObject.ifIndex -ResetServerAddresses -ErrorAction Stop
    } catch {
        Write-Error "Gagal mengembalikan DHCP: $($_.Exception.Message)"
        exit 1
    }

    Get-NetFirewallRule -Group "VDLINK" -ErrorAction SilentlyContinue |
        Remove-NetFirewallRule -ErrorAction SilentlyContinue
    Write-Output "DHCP dan DNS adapter '$Adapter' dipulihkan; aturan grup VDLINK dihapus."
    exit 0
}

if ([string]::IsNullOrWhiteSpace($Ip)) {
    Stop-WithError "-Ip wajib diisi kecuali digunakan dengan -Restore."
}

$ipv4Addresses = @(Get-NetIPAddress -InterfaceIndex $adapterObject.ifIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue)
$ipv4Gateways = @(Get-NetRoute -InterfaceIndex $adapterObject.ifIndex -AddressFamily IPv4 -DestinationPrefix "0.0.0.0/0" -ErrorAction SilentlyContinue)
$dnsServers = @(Get-DnsClientServerAddress -InterfaceIndex $adapterObject.ifIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue)

$backup = [ordered]@{
    Adapter = $Adapter
    CapturedAt = (Get-Date).ToString("o")
    Addresses = @($ipv4Addresses | ForEach-Object {
        [ordered]@{ IPAddress = $_.IPAddress; PrefixLength = $_.PrefixLength }
    })
    Gateways = @($ipv4Gateways | ForEach-Object { $_.NextHop })
    DNSServers = @($dnsServers | ForEach-Object { $_.ServerAddresses })
}
$backup | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $BackupFile -Encoding UTF8
Write-Output "Konfigurasi lama disimpan ke '$BackupFile'."

try {
    Set-NetIPInterface -InterfaceIndex $adapterObject.ifIndex -Dhcp Disabled -ErrorAction Stop
    foreach ($address in $ipv4Addresses) {
        Remove-NetIPAddress -InterfaceIndex $adapterObject.ifIndex -IPAddress $address.IPAddress -Confirm:$false -ErrorAction SilentlyContinue
    }
    foreach ($gateway in $ipv4Gateways) {
        Remove-NetRoute -InterfaceIndex $adapterObject.ifIndex -DestinationPrefix "0.0.0.0/0" -NextHop $gateway.NextHop -Confirm:$false -ErrorAction SilentlyContinue
    }
    $prefixLength = [Net.IPAddress]::Parse($Mask).GetAddressBytes()
    $ones = 0
    foreach ($octet in $prefixLength) {
        for ($bit = 7; $bit -ge 0; $bit--) {
            if (($octet -band (1 -shl $bit)) -ne 0) { $ones++ } else { break }
        }
        if ($octet -ne 255) { break }
    }
    New-NetIPAddress -InterfaceIndex $adapterObject.ifIndex -IPAddress $Ip -PrefixLength $ones -AddressFamily IPv4 -ErrorAction Stop | Out-Null
    Set-DnsClientServerAddress -InterfaceIndex $adapterObject.ifIndex -ResetServerAddresses -ErrorAction Stop
} catch {
    Write-Error "Gagal mengatur IP statis: $($_.Exception.Message)"
    exit 1
}

if ($Firewall) {
    if (-not $FirewallSubnet) { $FirewallSubnet = Get-SubnetCidr $Ip $Mask }
    Get-NetFirewallRule -Group "VDLINK" -ErrorAction SilentlyContinue |
        Remove-NetFirewallRule -ErrorAction SilentlyContinue

    New-NetFirewallRule -DisplayName "VDLINK UDP 1234" -Group "VDLINK" -Direction Inbound `
        -Action Allow -Protocol UDP -LocalPort 1234 -RemoteAddress $FirewallSubnet `
        -Profile Any -ErrorAction Stop | Out-Null
    New-NetFirewallRule -DisplayName "VDLINK ICMP Echo" -Group "VDLINK" -Direction Inbound `
        -Action Allow -Protocol ICMPv4 -IcmpType 8 -RemoteAddress $FirewallSubnet `
        -Profile Any -ErrorAction Stop | Out-Null
}

Write-Output "Adapter '$Adapter' diatur ke $Ip/$Mask tanpa gateway dan DNS."
