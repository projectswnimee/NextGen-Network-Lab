param(
  [string[]]$PiAddresses=@('192.168.1.84','192.168.1.68'),
  [string]$ReceiverAddress='',
  [int]$Duration=15,
  [string]$Python="$env:USERPROFILE/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe",
  [string]$Key="$env:USERPROFILE/.ssh/nextgen_lab_ed25519",
  [string]$Iperf="$env:USERPROFILE/Downloads/iperf-2.2.1-win64.exe"
)
$ErrorActionPreference='Stop'
$taskDirectory=Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $taskDirectory
foreach($file in @($Python,$Key,$Iperf)){if(-not (Test-Path -LiteralPath $file)){throw "Required local file missing: $file"}}
if(-not $ReceiverAddress){$ReceiverAddress=(Get-NetIPAddress -InterfaceAlias 'Wi-Fi' -AddressFamily IPv4 | Where-Object {$_.AddressState -eq 'Preferred'} | Select-Object -First 1).IPAddress}
if(-not $ReceiverAddress){throw 'No current Wi-Fi IPv4 address found'}
if(-not (Get-NetIPAddress -AddressFamily IPv4 | Where-Object {$_.IPAddress -eq $ReceiverAddress})){throw 'Receiver address is not assigned to this laptop'}
$config=Get-Content -LiteralPath traffic/pilot-template.json -Raw | ConvertFrom-Json
$config.run_id='PILOT_'+[datetime]::UtcNow.ToString('yyyyMMddTHHmmssZ')+'_'+(Get-Random -Minimum 1000 -Maximum 9999)
$config.receiver_host=$ReceiverAddress;$config.report_host=$ReceiverAddress;$config.duration_s=$Duration
New-Item -ItemType Directory -Path traffic/runs -Force | Out-Null
$configPath=Join-Path $taskDirectory ('traffic/runs/'+$config.run_id+'.json')
$config | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath $configPath -Encoding utf8
Write-Host "Starting $($config.run_id). Confirm firewall source addresses match the current Pi addresses."
& $Python -m lab.pilot --config $configPath --hosts @PiAddresses --key $Key --iperf $Iperf
if($LASTEXITCODE -ne 0){throw 'Pilot failed validation; inspect its preserved execution.json and validation.json'}
