# Read-only Windows PowerShell inventory. No packet capture or test connection.
[CmdletBinding()]
param([ipaddress]$GuestIPv4)

$ErrorActionPreference = 'Stop'
$result = [ordered]@{ hns = 'unknown'; switch = 'unknown' }
try {
    $networks = @(Get-HnsNetwork)
    $network = @($networks | Where-Object { $_.Name -eq 'WSL' -and $_.Id })
    if ($network.Count -eq 1) {
        $endpoints = @(Get-HnsEndpoint)
        if (@($endpoints | Where-Object { $_ -is [string] }).Count) { throw 'inventory unavailable' }
        $attached = @($endpoints | Where-Object { $_.VirtualNetwork -eq $network[0].Id })
        $result.hns = 'read'
        $result.endpointCount = $attached.Count
        $result.networkType = $network[0].Type
        if ($GuestIPv4) {
            $result.guestAddressMatched = @($attached | Where-Object { $_.IPAddress -eq $GuestIPv4.IPAddressToString }).Count -gt 0
        }
        $hostIps = @(Get-NetIPAddress -InterfaceAlias 'vEthernet (WSL)' -AddressFamily IPv4 |
            Select-Object -ExpandProperty IPAddress)
        $gateways = @($network[0].Subnets | ForEach-Object { $_.GatewayAddress })
        $result.hostAddressMatchesSubnetGateway = @($gateways | Where-Object { $_ -in $hostIps }).Count -gt 0
        $result.endpointPolicyTypes = @($attached | ForEach-Object { $_.Policies } |
            Where-Object { $_.Type } | Select-Object -ExpandProperty Type -Unique)
        $result.networkPolicyCount = @($network[0].Policies | Where-Object { $_ }).Count
    }
} catch { $result.hns = 'unavailable' }

try {
    $ns = 'root/virtualization/v2'
    $switch = @(Get-CimInstance -Namespace $ns -ClassName Msvm_VirtualEthernetSwitch |
        Where-Object ElementName -eq 'WSL')
    if ($switch.Count -eq 1) {
        $ports = @(Get-CimInstance -Namespace $ns -ClassName Msvm_EthernetSwitchPort |
            Where-Object SystemName -eq $switch[0].Name)
        $ext = @(Get-CimInstance -Namespace $ns -ClassName Msvm_EthernetSwitchExtension |
            Where-Object SystemName -eq $switch[0].Name)
        $result.switch = 'read'
        $result.portEnabledStates = @($ports | ForEach-Object { [int]$_.EnabledState })
        $result.extensions = @($ext | Select-Object ElementName, EnabledState)
    }
} catch { $result.switch = 'unavailable'; $result.switchError = $_.FullyQualifiedErrorId.Split(',')[0] }
try {
    $vfp="$env:WINDIR/System32/vfpctrl.exe"
    $hostMac=(Get-NetAdapter -Name 'vEthernet (WSL)').MacAddress -replace '[:-]',''
    $guestMacs=@($attached | Where-Object { $_.MacAddress } | ForEach-Object { $_.MacAddress -replace '[:-]','' })
    $list=& $vfp /list-vmswitch-port
    if($LASTEXITCODE){throw 'Port inventory unavailable'}
    $blocks=($list -join "`n") -split '(?im)(?=^\s*Port name\s*:)'
    $ports=@(foreach($block in $blocks) {
        if ($block -notmatch '(?im)^\s*Switch Friendly name\s*:\s*WSL\s*$') {continue}
        $port=[regex]::Match($block,'(?im)^\s*Port name\s*:\s*([{}a-f0-9-]{36,38})\s*$').Groups[1].Value
        if (!$port) {throw 'Unrecognized WSL port name'}
        $null=@(& $vfp /port $port /get-port-state 2>&1)
        $stateExit=$LASTEXITCODE
        $null=@(& $vfp /port $port /list-layer 2>&1)
        $layerExit=$LASTEXITCODE
        $mac = [regex]::Match($block,'(?im)^\s*MAC address\s*:\s*([0-9A-Fa-f:-]+)').Groups[1].Value -replace '[:-]',''
        $side = 'unknown'
        if ($mac -and $mac -eq $hostMac) { $side = 'host' }
        elseif ($mac -and $mac -in $guestMacs) { $side = 'guest' }
        $record = [ordered]@{ side = $side; stateQueryExit = $stateExit; layerQueryExit = $layerExit }
        foreach ($label in 'Ingress Packet Drops','Egress Packet Drops','Ingress VFP Drops','Egress VFP Drops',
                'Egress Packet Drops: Not Accepted','Egress Packet Drops: Failed PVLAN Setting') {
            $pattern = '(?im)^\s*' + [regex]::Escape($label) + '\s*:\s*([0-9]+)\s*$'
            $value = [regex]::Match($block, $pattern)
            if ($value.Success) { $record[$label] = [long]$value.Groups[1].Value }
        }
        [pscustomobject]$record
    })
    $result.vfpPorts = $ports
} catch { $result.vfpInventory = 'unavailable' }
$result | ConvertTo-Json -Depth 4
