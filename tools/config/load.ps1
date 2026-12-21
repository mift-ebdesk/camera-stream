# Dot-source this file to resolve local credentials and camera profiles.

$script:ConfigDir = $PSScriptRoot
$script:RepoRoot = Split-Path -Parent (Split-Path -Parent $script:ConfigDir)
$script:CredentialFile = Join-Path $script:RepoRoot "templates\credential\ips.env"
$script:CameraDir = Join-Path $script:RepoRoot "templates\camera"
$script:CredentialEnv = [System.Collections.Generic.Dictionary[string,string]]::new([System.StringComparer]::Ordinal)

if (Test-Path -LiteralPath $script:CredentialFile) {
    foreach ($line in Get-Content -LiteralPath $script:CredentialFile -Encoding UTF8) {
        $trimmed = $line.Trim()
        if (-not $trimmed -or $trimmed.StartsWith("#")) { continue }
        $separator = $trimmed.IndexOf("=")
        if ($separator -lt 1) { continue }
        $key = $trimmed.Substring(0, $separator).Trim()
        $value = $trimmed.Substring($separator + 1).Trim()
        if ($value.Length -ge 2 -and (($value.StartsWith('"') -and $value.EndsWith('"')) -or ($value.StartsWith("'") -and $value.EndsWith("'")))) {
            $value = $value.Substring(1, $value.Length - 2)
        }
        if ($key) { $script:CredentialEnv[$key] = $value }
    }
}

function Resolve-CredentialValue {
    param(
        [string]$Value = "",
        [string]$DefaultKey = ""
    )
    if ([string]::IsNullOrWhiteSpace($Value)) {
        if (-not $DefaultKey) { return $null }
        if ($script:CredentialEnv.ContainsKey($DefaultKey) -and $script:CredentialEnv[$DefaultKey]) {
            return $script:CredentialEnv[$DefaultKey]
        }
        return $null
    }
    $trimmed = $Value.Trim()
    if ($script:CredentialEnv.ContainsKey($trimmed)) {
        if ($script:CredentialEnv[$trimmed]) {
            return $script:CredentialEnv[$trimmed]
        }
        throw "Credential '$trimmed' is empty in templates/credential/ips.env; fill in a value or remove the key."
    }
    if ($trimmed -cmatch '\A[A-Z][A-Z0-9_]*\z') {
        throw "Credential '$trimmed' is not defined in templates/credential/ips.env; copy templates/credential/ips.example.env to templates/credential/ips.env."
    }
    return $trimmed
}

function Resolve-CredentialEndpoint {
    param(
        [string]$Value = "",
        [string]$DefaultKey = ""
    )
    $trimmed = if ($null -eq $Value) { "" } else { $Value.Trim() }
    $separator = $trimmed.IndexOf(":")
    if ($trimmed -and $separator -ge 0 -and $trimmed.LastIndexOf(":") -eq $separator) {
        $hostValue = $trimmed.Substring(0, $separator).Trim()
        $portValue = $trimmed.Substring($separator + 1).Trim()
        $resolved = Resolve-CredentialValue -Value $hostValue
        if (-not $resolved) {
            throw "Host in '$trimmed' is empty."
        }
        return "${resolved}:${portValue}"
    }
    return Resolve-CredentialValue -Value $trimmed -DefaultKey $DefaultKey
}

function Test-CameraProfileName {
    param([string]$Name)
    return ($Name -cmatch '\A[A-Za-z0-9][A-Za-z0-9_-]*\z')
}

function Get-CurrentCameraPlatform {
    if ($env:OS -eq "Windows_NT") { return "windows" }
    if (Test-Path -LiteralPath "/proc/version") { return "linux" }
    throw "Unsupported platform for camera profiles."
}

function Get-CameraConfigPath {
    param([string]$Name)
    if (-not (Test-CameraProfileName -Name $Name)) {
        throw "Invalid camera profile name '$Name'; use letters, digits, '_' and '-'."
    }
    return (Join-Path $script:CameraDir "$Name.json")
}

function Test-CameraConfig {
    param([string]$Name = "")
    if ([string]::IsNullOrWhiteSpace($Name)) { return $false }
    if (-not (Test-CameraProfileName -Name $Name)) { return $false }
    return (Test-Path -LiteralPath (Get-CameraConfigPath -Name $Name))
}

function Get-CameraNames {
    if (-not (Test-Path -LiteralPath $script:CameraDir)) { return @() }
    $names = New-Object System.Collections.Generic.List[string]
    foreach ($file in Get-ChildItem -LiteralPath $script:CameraDir -Filter "*.json" -File | Sort-Object Name) {
        if (Test-CameraProfileName -Name $file.BaseName) {
            $names.Add($file.BaseName)
        }
    }
    return $names.ToArray()
}

function Assert-CameraObject {
    param($Value, [string]$Context)
    if ($null -eq $Value -or $Value -is [System.Array] -or $Value -isnot [System.Management.Automation.PSCustomObject]) {
        throw "${Context} must be a JSON object."
    }
}

function Assert-CameraAllowedProperties {
    param($Object, [string[]]$Allowed, [string]$Context)
    $unknown = @($Object.PSObject.Properties.Name | Where-Object { $Allowed -cnotcontains $_ })
    if ($unknown.Count -gt 0) {
        throw ("{0} has unknown key(s): {1}." -f $Context, ($unknown -join ", "))
    }
}

function Assert-CameraPositiveInt {
    param($Value, [string]$Context)
    $isNumber = ($Value -is [int] -or $Value -is [long])
    if (-not $isNumber -or [long]$Value -le 0 -or [long]$Value -gt [int]::MaxValue) {
        throw "${Context} must be a positive integer."
    }
    return [int]$Value
}

function Assert-CameraString {
    param($Value, [string]$Context)
    if ($Value -isnot [string] -or [string]::IsNullOrWhiteSpace($Value)) {
        throw "${Context} must be a non-empty string."
    }
    return $Value.Trim()
}

function Get-CameraConfig {
    param([string]$Name)
    $path = Get-CameraConfigPath -Name $Name
    $relative = "templates/camera/$Name.json"
    if (-not (Test-Path -LiteralPath $path)) {
        throw "Camera profile '$Name' was not found at $relative."
    }
    try {
        $data = Get-Content -Raw -Encoding UTF8 -LiteralPath $path | ConvertFrom-Json
    } catch {
        throw "${relative}: invalid JSON: $($_.Exception.Message)"
    }
    Assert-CameraObject -Value $data -Context $relative
    Assert-CameraAllowedProperties -Object $data -Allowed @("schema_version", "device", "default_profile", "profiles") -Context $relative
    if (-not ($data.PSObject.Properties.Name -ccontains "schema_version")) {
        throw "${relative}: schema_version must be 1."
    }
    $schemaVersion = $data.schema_version
    if (($schemaVersion -isnot [int] -and $schemaVersion -isnot [long]) -or [long]$schemaVersion -ne 1) {
        throw "${relative}: schema_version must be 1."
    }

    if (-not ($data.PSObject.Properties.Name -ccontains "device")) { throw "${relative}: device is required." }
    Assert-CameraObject -Value $data.device -Context "${relative}: device"
    Assert-CameraAllowedProperties -Object $data.device -Allowed @("windows", "linux") -Context "${relative}: device"
    $deviceNames = @($data.device.PSObject.Properties.Name)
    if ($deviceNames.Count -eq 0) {
        throw "${relative}: device must define at least 'windows' or 'linux'."
    }
    foreach ($deviceName in $deviceNames) {
        $deviceValue = Assert-CameraString -Value $data.device.$deviceName -Context "${relative}: device.$deviceName"
        $data.device.$deviceName = $deviceValue
    }

    if (-not ($data.PSObject.Properties.Name -ccontains "profiles")) { throw "${relative}: profiles is required." }
    Assert-CameraObject -Value $data.profiles -Context "${relative}: profiles"
    $profileNames = @($data.profiles.PSObject.Properties.Name)
    if ($profileNames.Count -eq 0) { throw "${relative}: profiles must not be empty." }

    foreach ($profileName in $profileNames) {
        if (-not (Test-CameraProfileName -Name $profileName)) {
            throw "${relative}: invalid profile name '$profileName'; use letters, digits, '_' and '-'."
        }
        $context = "${relative}: profiles.$profileName"
        $profile = $data.profiles.$profileName
        Assert-CameraObject -Value $profile -Context $context
        Assert-CameraAllowedProperties -Object $profile -Allowed @("capture", "output", "fps", "bitrate_kbps", "gop") -Context $context

        if (-not ($profile.PSObject.Properties.Name -ccontains "capture")) { throw "${context}: capture is required." }
        $capture = $profile.capture
        Assert-CameraObject -Value $capture -Context "${context}.capture"
        Assert-CameraAllowedProperties -Object $capture -Allowed @("width", "height", "fallbacks") -Context "${context}.capture"
        [void](Assert-CameraPositiveInt -Value $capture.width -Context "${context}.capture.width")
        [void](Assert-CameraPositiveInt -Value $capture.height -Context "${context}.capture.height")
        if ($capture.PSObject.Properties.Name -ccontains "fallbacks") {
            if ($capture.fallbacks -isnot [System.Array]) {
                throw "${context}.capture.fallbacks must be a list."
            }
            $index = 0
            foreach ($fallback in $capture.fallbacks) {
                $fallbackContext = "${context}.capture.fallbacks[$index]"
                Assert-CameraObject -Value $fallback -Context $fallbackContext
                Assert-CameraAllowedProperties -Object $fallback -Allowed @("width", "height") -Context $fallbackContext
                [void](Assert-CameraPositiveInt -Value $fallback.width -Context "${fallbackContext}.width")
                [void](Assert-CameraPositiveInt -Value $fallback.height -Context "${fallbackContext}.height")
                $index++
            }
        }

        if (-not ($profile.PSObject.Properties.Name -ccontains "output")) { throw "${context}: output is required." }
        $output = $profile.output
        Assert-CameraObject -Value $output -Context "${context}.output"
        Assert-CameraAllowedProperties -Object $output -Allowed @("width", "height") -Context "${context}.output"
        [void](Assert-CameraPositiveInt -Value $output.width -Context "${context}.output.width")
        [void](Assert-CameraPositiveInt -Value $output.height -Context "${context}.output.height")

        if (-not ($profile.PSObject.Properties.Name -ccontains "fps")) { throw "${context}: fps is required." }
        [void](Assert-CameraPositiveInt -Value $profile.fps -Context "${context}.fps")
        if (-not ($profile.PSObject.Properties.Name -ccontains "bitrate_kbps")) { throw "${context}: bitrate_kbps is required." }
        [void](Assert-CameraPositiveInt -Value $profile.bitrate_kbps -Context "${context}.bitrate_kbps")
        if ($profile.PSObject.Properties.Name -ccontains "gop") {
            [void](Assert-CameraPositiveInt -Value $profile.gop -Context "${context}.gop")
        }
    }

    if (-not ($data.PSObject.Properties.Name -ccontains "default_profile")) { throw "${relative}: default_profile is required." }
    $defaultProfile = Assert-CameraString -Value $data.default_profile -Context "${relative}: default_profile"
    if ($profileNames -cnotcontains $defaultProfile) {
        throw "${relative}: default_profile '$defaultProfile' is not defined in profiles."
    }
    $data.default_profile = $defaultProfile
    return $data
}

function Get-CameraProfile {
    param(
        [string]$Camera,
        [string]$Profile = "",
        [string]$Platform = ""
    )
    $data = Get-CameraConfig -Name $Camera
    $relative = "templates/camera/$Camera.json"
    if ([string]::IsNullOrWhiteSpace($Platform)) {
        $Platform = Get-CurrentCameraPlatform
    }
    $Platform = $Platform.ToLowerInvariant()
    if ($Platform -ne "windows" -and $Platform -ne "linux") {
        throw "Unsupported platform '$Platform'; expected 'windows' or 'linux'."
    }
    if (-not ($data.device.PSObject.Properties.Name -ccontains $Platform)) {
        throw "${relative} has no '$Platform' device entry for the current OS."
    }
    $device = [string]$data.device.$Platform
    $profileNames = @($data.profiles.PSObject.Properties.Name)
    $selected = if ([string]::IsNullOrWhiteSpace($Profile)) { $data.default_profile } else { $Profile.Trim() }
    if ($profileNames -cnotcontains $selected) {
        throw "Profile '$selected' is not defined for camera '$Camera' in ${relative}; available profiles: $($profileNames -join ', ')."
    }
    $profile = $data.profiles.$selected
    $fps = [int]$profile.fps
    $gop = if ($profile.PSObject.Properties.Name -ccontains "gop") { [int]$profile.gop } else { $fps }
    $fallbacks = @()
    if ($profile.capture.PSObject.Properties.Name -ccontains "fallbacks") {
        foreach ($fallback in $profile.capture.fallbacks) {
            $fallbacks += [pscustomobject]@{
                Width = [int]$fallback.width
                Height = [int]$fallback.height
            }
        }
    }
    return [pscustomobject]@{
        Camera = $Camera
        Profile = $selected
        Platform = $Platform
        Device = $device
        CaptureWidth = [int]$profile.capture.width
        CaptureHeight = [int]$profile.capture.height
        CaptureFallbacks = $fallbacks
        OutputWidth = [int]$profile.output.width
        OutputHeight = [int]$profile.output.height
        Fps = $fps
        BitrateKbps = [int]$profile.bitrate_kbps
        Gop = $gop
        Path = $relative
    }
}
