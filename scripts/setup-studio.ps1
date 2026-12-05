param([switch]$SkipInstall)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
Push-Location -LiteralPath $root
try {
    if (-not $SkipInstall) {
        & .venv/Scripts/python.exe -m pip install -e '.[studio]'
        if ($LASTEXITCODE) { throw 'Studio Python setup failed' }
    }
    $node=(Get-Command node -ErrorAction Stop).Source
    if (-not (Test-Path -LiteralPath frontend/node_modules/typescript/bin/tsc)) {
        $pnpm=Get-Command pnpm -ErrorAction SilentlyContinue
        $bundled=Join-Path (Split-Path (Split-Path $node)) 'node_modules/pnpm/bin/pnpm.cjs'
        if ($pnpm) { & $pnpm.Source --dir frontend install --frozen-lockfile --ignore-scripts --node-linker=hoisted }
        elseif (Test-Path -LiteralPath $bundled) { & $node $bundled --dir frontend install --frozen-lockfile --ignore-scripts --node-linker=hoisted }
        else { throw 'Install Node.js 22+ and pnpm 11, then rerun setup. No global packages were changed.' }
        if ($LASTEXITCODE) { throw 'Frontend dependency setup failed' }
    }
    & $node frontend/node_modules/typescript/bin/tsc -b frontend
    if ($LASTEXITCODE) { throw 'TypeScript check failed' }
    Push-Location -LiteralPath frontend
    try { & $node node_modules/vite/bin/vite.js build; if ($LASTEXITCODE) { throw 'Frontend build failed' } }
    finally { Pop-Location }
} finally { Pop-Location }
