param([string]$Python)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Push-Location -LiteralPath $root
try {
    $venv = Join-Path $root '.venv/Scripts/python.exe'
    if (-not (Test-Path -LiteralPath $venv)) {
        if ($Python) { & $Python -m venv .venv } else { py -3.11 -m venv .venv }
        if ($LASTEXITCODE) { throw 'Python 3.11 virtual environment setup failed' }
    }
    & $venv -m pip install -e '.[gateway,creative,studio]' pytest pytest-socket
    if ($LASTEXITCODE) { throw 'Project dependency installation failed' }
} finally { Pop-Location }
