param([string[]]$PiAddresses=@('10.77.10.142'),[int]$Duration=15,[ValidateSet('fixed','reactive')][string]$Policy='reactive',[double]$ThresholdMs=150,[string]$Python="$env:USERPROFILE/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe")
$ErrorActionPreference='Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
& $Python -m lab.routed --hosts @PiAddresses --duration $Duration --policy $Policy --threshold-ms $ThresholdMs --key "$env:USERPROFILE/.ssh/nextgen_lab_ed25519" --iperf "$env:USERPROFILE/Downloads/iperf-2.2.1-win64.exe"
if($LASTEXITCODE -ne 0){throw 'Routed run failed; preserve its raw evidence and inspect controller launch/validation logs'}
