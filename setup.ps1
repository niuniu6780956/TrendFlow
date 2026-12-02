param([string]$Python = '.venv/Scripts/python.exe', [switch]$InstallLegacyMcp)
$ErrorActionPreference = 'Stop'
$projectRoot = $PSScriptRoot
if ($InstallLegacyMcp) {
    $toolsRoot = Join-Path $projectRoot '.tools/codex-mcp'
    New-Item -ItemType Directory -Force $toolsRoot | Out-Null
    $download = Join-Path $toolsRoot 'codex.zip'
    # Optional historical compatibility only; main executor uses the installed Codex.
    if (-not (Test-Path -LiteralPath (Join-Path $toolsRoot 'bin/codex-x86_64-pc-windows-msvc.exe'))) {
    Invoke-WebRequest 'https://github.com/openai/codex/releases/download/rust-v0.153.0/codex-x86_64-pc-windows-msvc.exe.zip' -OutFile $download
    Expand-Archive -LiteralPath $download -DestinationPath (Join-Path $toolsRoot 'bin') -Force
    }
}
& $Python -m pip install -e $projectRoot
if ($LASTEXITCODE -ne 0) { throw 'Python dependency installation failed' }
& $Python -m trendflow doctor
if ($LASTEXITCODE -ne 0) { throw 'App Server diagnostic failed' }
