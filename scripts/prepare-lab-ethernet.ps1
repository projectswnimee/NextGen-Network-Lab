$ErrorActionPreference='Stop'
$labRoot=Split-Path -Parent $PSScriptRoot
$statusPath=Join-Path $labRoot 'results/ethernet-setup-status.json'
try {
  if(-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)){throw 'Administrator rights required'}
  $adapter=Get-NetAdapter -Name 'Ethernet'
  if($adapter.InterfaceDescription -ne 'Realtek PCIe GbE Family Controller'){throw 'Unexpected Ethernet adapter; refusing to modify it'}
  if($adapter.Status -ne 'Up'){throw 'Connect controller Ethernet cable first'}
  $backup=[ordered]@{utc=[datetime]::UtcNow.ToString('o');adapter=$adapter.Name;interface_index=$adapter.ifIndex;addresses=@(Get-NetIPAddress -InterfaceIndex $adapter.ifIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue | Select-Object IPAddress,PrefixLength,PrefixOrigin);interfaces=@(Get-NetIPInterface -InterfaceIndex $adapter.ifIndex -AddressFamily IPv4 | Select-Object Dhcp,InterfaceMetric);routes=@(Get-NetRoute -InterfaceIndex $adapter.ifIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue | Select-Object DestinationPrefix,NextHop,RouteMetric);disabled_sharing=@()}
  $backupPath=Join-Path $labRoot ('results/ethernet-before-'+[datetime]::UtcNow.ToString('yyyyMMddTHHmmssZ')+'.json')
  $backup | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $backupPath
  $sharingManager=New-Object -ComObject HNetCfg.HNetShare
  foreach($connection in $sharingManager.EnumEveryConnection()){
    $properties=$sharingManager.NetConnectionProps($connection)
    $sharing=$sharingManager.INetSharingConfigurationForINetConnection($connection)
    if($properties.Name -in @('Wi-Fi','Ethernet') -and $sharing.SharingEnabled){
      $backup.disabled_sharing+=@{name=$properties.Name;type=$sharing.SharingConnectionType}
      $backup | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $backupPath
      $sharing.DisableSharing()
    }
  }
  Set-NetIPInterface -InterfaceIndex $adapter.ifIndex -AddressFamily IPv4 -Dhcp Disabled
  foreach($address in @(Get-NetIPAddress -InterfaceIndex $adapter.ifIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue)){
    if($address.IPAddress -ne '10.77.20.2'){Remove-NetIPAddress -InterfaceIndex $adapter.ifIndex -IPAddress $address.IPAddress -Confirm:$false}
  }
  if(-not (Get-NetIPAddress -InterfaceIndex $adapter.ifIndex -IPAddress '10.77.20.2' -ErrorAction SilentlyContinue)){
    New-NetIPAddress -InterfaceIndex $adapter.ifIndex -IPAddress '10.77.20.2' -PrefixLength 24 | Out-Null
  }
  $route=Get-NetRoute -InterfaceIndex $adapter.ifIndex -DestinationPrefix '10.77.10.0/24' -ErrorAction SilentlyContinue
  if($route -and $route.NextHop -ne '10.77.20.1'){throw 'Conflicting lab return route; inspect manually'}
  if(-not $route){New-NetRoute -InterfaceIndex $adapter.ifIndex -DestinationPrefix '10.77.10.0/24' -NextHop '10.77.20.1' -RouteMetric 10 | Out-Null}
  foreach($name in @('NextGen-Lab-Ethernet-UDP','NextGen-Lab-Ethernet-TCP','NextGen-Lab-Ethernet-Ping')){
    Get-NetFirewallRule -Name $name -ErrorAction SilentlyContinue | Remove-NetFirewallRule
  }
  $scope=@('10.77.10.0/24','10.77.20.1')
  New-NetFirewallRule -Name 'NextGen-Lab-Ethernet-UDP' -DisplayName 'NextGen lab Ethernet UDP' -Direction Inbound -Action Allow -Protocol UDP -LocalPort 5005,5006,5010 -RemoteAddress $scope -LocalAddress '10.77.20.2' -InterfaceAlias Ethernet -Profile Any | Out-Null
  New-NetFirewallRule -Name 'NextGen-Lab-Ethernet-TCP' -DisplayName 'NextGen lab Ethernet TCP' -Direction Inbound -Action Allow -Protocol TCP -LocalPort 5001 -RemoteAddress $scope -LocalAddress '10.77.20.2' -InterfaceAlias Ethernet -Profile Any | Out-Null
  New-NetFirewallRule -Name 'NextGen-Lab-Ethernet-Ping' -DisplayName 'NextGen lab Ethernet ping' -Direction Inbound -Action Allow -Protocol ICMPv4 -IcmpType 8 -RemoteAddress $scope -LocalAddress '10.77.20.2' -InterfaceAlias Ethernet -Profile Any | Out-Null
  @{status='applied';utc=[datetime]::UtcNow.ToString('o');address='10.77.20.2/24';route='10.77.10.0/24 via 10.77.20.1';backup=$backupPath} | ConvertTo-Json | Set-Content -LiteralPath $statusPath
} catch {
  @{status='failed';utc=[datetime]::UtcNow.ToString('o');error=$_.Exception.Message} | ConvertTo-Json | Set-Content -LiteralPath $statusPath
  throw
}


