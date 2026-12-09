$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Push-Location -LiteralPath $root
try {
    $python = Join-Path $root '.venv/Scripts/python.exe'
    & $python -m pytest -q --disable-socket tests/test_agent_registry.py tests/test_agent_contracts.py tests/test_studio_d1.py tests/test_prepared_e1.py tests/test_segments_e2.py tests/test_segment_planning_e21.py tests/test_segment_tasks_e21.py tests/test_creative_memory.py tests/test_creative_intelligence.py tests/test_chapters_d4.py tests/test_workbench_f1.py tests/test_workbench_f2.py tests/test_workbench_f3.py
    if ($LASTEXITCODE) { throw 'Offline role checks failed' }
    & $python -c "from trendflow.gateway import Registry; r=Registry('examples/gateway'); assert r.models['demo_writer'].provider in r.providers"
    if ($LASTEXITCODE) { throw 'Example gateway configuration failed validation' }
} finally { Pop-Location }
