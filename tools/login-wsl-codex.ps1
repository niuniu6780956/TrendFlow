# Interactive official sign-in only; no credential copying or extraction.
& wsl.exe --distribution Ubuntu-24.04 --user trendflow --exec /opt/trendflow/codex/codex login --device-auth
if($LASTEXITCODE -ne 0){throw 'Official Linux Codex device sign-in did not finish successfully'}
