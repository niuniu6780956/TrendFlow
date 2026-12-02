$ErrorActionPreference='Stop'
$projectRoot=Split-Path $PSScriptRoot -Parent
$logRoot=Join-Path $projectRoot 'logs/environment-setup'
New-Item -ItemType Directory -Force $logRoot | Out-Null
# Run as the normal desktop user after Windows restart. No account credentials
# are copied into Linux; Codex sign-in is performed through its official login.
& wsl.exe --status
if($LASTEXITCODE -ne 0){throw 'WSL is not ready. Complete the Windows restart first.'}
$distros=(& wsl.exe --list --quiet 2>$null) -replace "`0",''
if($distros -notcontains 'Ubuntu-24.04'){
    & wsl.exe --install --distribution Ubuntu-24.04 --web-download --no-launch
    if($LASTEXITCODE -ne 0){throw 'Ubuntu installation failed; no existing distribution was changed.'}
}
@{Stage='ubuntu-installed';Distro='Ubuntu-24.04';Next='Initialize a non-root Linux user, install rendering runtimes, and sign in with official Codex login. Strict sandbox validation is still required.'} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $logRoot 'wsl-continuation.json') -Encoding UTF8
Write-Host 'Ubuntu installed. Continue with non-root initialization and official Codex sign-in; do not copy Windows Codex credentials.'
