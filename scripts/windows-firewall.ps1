param([string[]]$PiAddresses=@('192.168.1.84','192.168.1.68'))
$ErrorActionPreference='Stop'
$taskDirectory=Split-Path -Parent $PSScriptRoot
$isAdmin=([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if(-not $isAdmin){throw 'Windows requires administrator approval to create inbound firewall rules.'}
foreach($address in $PiAddresses){[void][ipaddress]::Parse($address)}
$rules=@(
  @{Name='NextGen-Lab-v1-UDP';Protocol='UDP';Ports=@('5005','5006','5010')},
  @{Name='NextGen-Lab-v1-TCP';Protocol='TCP';Ports=@('5001')}
)
foreach($rule in $rules){
  $existing=Get-NetFirewallRule -Name $rule.Name -ErrorAction SilentlyContinue
  if($existing){$existing | Remove-NetFirewallRule}
  New-NetFirewallRule -Name $rule.Name -DisplayName $rule.Name -Direction Inbound -Action Allow -Enabled True -Profile Any -Protocol $rule.Protocol -LocalPort $rule.Ports -RemoteAddress $PiAddresses -InterfaceAlias 'Wi-Fi' | Out-Null
}
@{status='applied';utc=[datetime]::UtcNow.ToString('o');remote_addresses=$PiAddresses;interface='Wi-Fi';udp=@(5005,5006,5010);tcp=@(5001)} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $taskDirectory 'results/firewall-status.json')
