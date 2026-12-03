[CmdletBinding()]
param([switch]$StartBridge)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$dir = Join-Path $root '.tools/c5-bridge'
$exe = Join-Path $dir 'TrendFlowBridge.exe'
$port = 38641
$name = 'TrendFlow-C5-OneTunnel'
$iface = 'vEthernet (WSL)'
New-Item -ItemType Directory -Force -Path $dir | Out-Null
$source = Join-Path $PSScriptRoot 'TrendFlowBridge.cs'
$compiler = Join-Path $env:WINDIR 'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
$existing = @(Get-NetFirewallRule -PolicyStore ActiveStore | Where-Object Name -eq $name)
if (!$StartBridge -and $existing.Count) { throw 'Remove the prior dedicated rule before preparing a new binary.' }
if (!$StartBridge) {
    & $compiler /nologo "/out:$exe" $source
    if ($LASTEXITCODE) { throw 'Bridge build failed' }
} elseif (!(Test-Path -LiteralPath $exe)) { throw 'Run the offline build and local preview first' }

$route = & wsl.exe -d Ubuntu-24.04 -u trendflow --exec ip -j route get 1.1.1.1
if ($LASTEXITCODE) { throw 'Cannot identify the active guest route' }
$route = @($route | ConvertFrom-Json)[0]
$guest = ([ipaddress]$route.prefsrc).IPAddressToString
$local = ([ipaddress]$route.gateway).IPAddressToString
if ($local -notin (Get-NetIPAddress -InterfaceAlias $iface -AddressFamily IPv4).IPAddress) { throw 'Guest gateway does not match the host interface' }
$proxy = Get-ItemProperty 'HKCU:/Software/Microsoft/Windows/CurrentVersion/Internet Settings'
if (!$proxy.ProxyEnable -or $proxy.ProxyServer -notmatch '^127\.0\.0\.1:(\d+)$') { throw 'Expected enabled local system proxy' }
$upstream = [int]$Matches[1]
$owners = @(Get-NetTCPConnection -State Listen -LocalPort $upstream)
if ($owners.Count -ne 1 -or $owners[0].LocalAddress -ne '127.0.0.1' -or
    (Get-Process -Id $owners[0].OwningProcess).ProcessName -ne 'FlClashCore') { throw 'Loopback upstream ownership mismatch' }
if (Get-NetTCPConnection -State Listen | Where-Object LocalPort -eq $port) { throw 'Dedicated port occupied' }

$profiles = @(Get-NetFirewallProfile -PolicyStore ActiveStore)
if ($profiles.Count -ne 3 -or @($profiles | Where-Object {
    "$($_.Enabled)" -ne 'True' -or "$($_.DefaultInboundAction)" -ne 'Block' -or
    "$($_.AllowLocalFirewallRules)" -ne 'True' -or "$($_.AllowInboundRules)" -ne 'True'
}).Count) { throw 'Effective profile or policy prevents a verified local exception' }
$blocks = @(Get-NetFirewallRule -PolicyStore ActiveStore -Enabled True -Direction Inbound -Action Block)
foreach ($filter in @($blocks | Get-NetFirewallApplicationFilter)) {
    $program = [Environment]::ExpandEnvironmentVariables([string]$filter.Program)
    if (!$program -or $program -eq 'Any' -or $exe -like $program) { throw 'Potential matching explicit block. Stop for policy-owner review.' }
}
$hash = (Get-FileHash -LiteralPath $exe).Hash
if ($StartBridge) {
    if ($existing.Count -ne 1 -or $env:TRENDFLOW_APPROVED_BRIDGE_SHA256 -ne $hash) { throw 'Dedicated rule and reviewed binary hash required' }
    $rule = $existing[0]
    $application = $rule | Get-NetFirewallApplicationFilter
    $addresses = $rule | Get-NetFirewallAddressFilter
    $ports = $rule | Get-NetFirewallPortFilter
    $interface = $rule | Get-NetFirewallInterfaceFilter
    if ($rule.PolicyStoreSourceType -ne 'Local' -or "$($rule.Enabled)" -ne 'True' -or
        $rule.Direction -ne 'Inbound' -or $rule.Action -ne 'Allow' -or $rule.EdgeTraversalPolicy -ne 'Block' -or
        $application.Program -ne $exe -or ($interface.InterfaceAlias -join ',') -ne $iface -or
        ($addresses.LocalAddress -join ',') -ne $local -or ($addresses.RemoteAddress -join ',') -ne $guest -or
        $ports.Protocol -ne 'TCP' -or ($ports.LocalPort -join ',') -ne "$port") {
        throw 'Effective rule does not match the reviewed interface, program and endpoint tuple'
    }
    & $exe $local $guest $upstream
    exit $LASTEXITCODE
}
# Local preview only. These strings are never executed by this script.
$safeExe = $exe.Replace("'","''")
"SHA256: $hash"
"New-NetFirewallRule -PolicyStore PersistentStore -Name '$name' -DisplayName '$name' -Direction Inbound -Action Allow -Enabled True -Profile Any -Protocol TCP -Program '$safeExe' -InterfaceAlias '$iface' -RemoteAddress '$guest' -LocalAddress '$local' -LocalPort $port -EdgeTraversalPolicy Block"
"Remove-NetFirewallRule -PolicyStore PersistentStore -Name '$name'"
