param([string]$ProjectRoot = (Split-Path $PSScriptRoot -Parent))
$ErrorActionPreference='Stop'
$reportDir=Join-Path $ProjectRoot 'logs/environment-setup'
New-Item -ItemType Directory -Force $reportDir | Out-Null
$report=[ordered]@{Stage='started';Features=@();RestartRequired=$false;AutomaticRestart=$false}
function Write-Report { $report | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $reportDir 'wsl-install.json') -Encoding UTF8 }
try {
    $principal=[Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
    if(-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)){throw 'Administrator approval is required'}
    $installer=Join-Path $ProjectRoot '.tools/wsl/wsl-x64.msi'
    $metadata=Get-Content -LiteralPath (Join-Path $ProjectRoot '.tools/wsl/release.json') -Raw | ConvertFrom-Json
    if(('sha256:'+(Get-FileHash -LiteralPath $installer -Algorithm SHA256).Hash.ToLowerInvariant()) -ne $metadata.Digest){throw 'Installer checksum mismatch'}
    $signature=Get-AuthenticodeSignature -LiteralPath $installer
    if($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notmatch 'O=Microsoft Corporation'){throw 'Microsoft installer signature validation failed'}
    foreach($name in @('Microsoft-Windows-Subsystem-Linux','VirtualMachinePlatform')){
        $before=Get-WindowsOptionalFeature -Online -FeatureName $name
        if($before.State -ne 'Enabled'){
            $change=Enable-WindowsOptionalFeature -Online -FeatureName $name -All -NoRestart
            if($change.RestartNeeded){$report.RestartRequired=$true}
        }
        $after=Get-WindowsOptionalFeature -Online -FeatureName $name
        $report.Features+=@{Name=$name;Before=$before.State.ToString();After=$after.State.ToString()}
        Write-Report
    }
    $report.Stage='installing-runtime';Write-Report
    $msiArgs=@('/i',('"'+$installer+'"'),'/qn','/norestart','/L*v',('"'+(Join-Path $reportDir 'wsl-msi.log')+'"'))
    $process=Start-Process -FilePath 'msiexec.exe' -ArgumentList $msiArgs -WindowStyle Hidden -Wait -PassThru
    $report.MsiExitCode=$process.ExitCode
    if($process.ExitCode -eq 3010){$report.RestartRequired=$true}
    elseif($process.ExitCode -ne 0){throw "WSL installer failed with exit code $($process.ExitCode)"}
    $report.Version=$metadata.Version
    if(Test-Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending'){$report.RestartRequired=$true}
    $report.Stage=if($report.RestartRequired){'restart-required'}else{'runtime-installed'}
    Write-Report
} catch {
    $report.Stage='failed';$report.Error=$_.Exception.Message;Write-Report
    exit 1
}
