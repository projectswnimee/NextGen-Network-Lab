param([Parameter(Mandatory=$true)][string]$Address,[switch]$Activate)
$ErrorActionPreference='Stop'
$labRoot=Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $labRoot
$key="$env:USERPROFILE/.ssh/nextgen_lab_ed25519"
$secret="$env:USERPROFILE/.ssh/nextgen_lab_hotspot.psk"
if(-not (Test-Path -LiteralPath $secret)){throw 'Private lab Wi-Fi credential is missing; do not substitute the SSH password'}
$sshOptions=@('-i',$key,'-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes')
$device=(& ssh.exe -T @sshOptions "nextgen@$Address" hostname).Trim()
if($LASTEXITCODE -ne 0 -or $device -notin @('nextgen-pi1','nextgen-pi2','nextgen-pi3')){throw 'Generator identity could not be verified'}
New-Item -ItemType Directory -Path releases -Force | Out-Null
$package=Join-Path $labRoot 'releases/generator-source.zip'
Compress-Archive -Path (Join-Path $labRoot 'lab/*.py') -DestinationPath $package -Force
& ssh.exe -T @sshOptions "nextgen@$Address" 'umask 077; mkdir -p ~/nextgen-lab-v1/lab ~/.config/nextgen-lab'
if($LASTEXITCODE -ne 0){throw 'Could not create generator folders'}
& scp.exe @sshOptions $package "nextgen@${Address}:nextgen-lab-v1/generator-source.zip"
if($LASTEXITCODE -ne 0){throw 'Source transfer failed'}
& scp.exe @sshOptions $secret "nextgen@${Address}:.config/nextgen-lab/hotspot.psk"
if($LASTEXITCODE -ne 0){throw 'Private credential transfer failed'}
& ssh.exe -T @sshOptions "nextgen@$Address" 'chmod 700 ~/.config/nextgen-lab; chmod 600 ~/.config/nextgen-lab/hotspot.psk; cd ~/nextgen-lab-v1 && python3 -m zipfile -e generator-source.zip lab && python3 -m compileall -q lab && iperf --version'
if($LASTEXITCODE -ne 0){throw 'Generator preparation or iPerf check failed'}
$activation=if($Activate){' --activate'}else{''}
& ssh.exe -tt @sshOptions "nextgen@$Address" "cd ~/nextgen-lab-v1 && sudo python3 -m lab.join --psk-file /home/nextgen/.config/nextgen-lab/hotspot.psk$activation"
if($LASTEXITCODE -ne 0){throw 'Wi-Fi profile preparation failed'}
Write-Host "Prepared $device. After activation, obtain its actual lab address from the controller DHCP leases."
