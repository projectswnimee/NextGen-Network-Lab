param([string]$Key="$env:USERPROFILE/.ssh/nextgen_lab_ed25519",[int]$Port=8765,[string]$Python="$env:USERPROFILE/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe")
$ErrorActionPreference='Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
& $Python -m lab.dashboard --key $Key --port $Port
if($LASTEXITCODE -ne 0){throw 'Dashboard exited with an error'}
