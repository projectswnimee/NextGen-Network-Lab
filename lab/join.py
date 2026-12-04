"""Prepare or activate the lab client profile without erasing existing Wi-Fi."""
import argparse
import os
import socket
from pathlib import Path
from .network import run,profiles
NAME='nextgen-lab-client-v1'
def install_recovery():
    service=Path('/etc/systemd/system/nextgen-lab-reconnect.service')
    timer=Path('/etc/systemd/system/nextgen-lab-reconnect.timer')
    for path in (service,timer):
        if path.exists() and 'NextGen lab' not in path.read_text():raise FileExistsError('Unexpected existing recovery unit')
    service.write_text('[Unit]\nDescription=NextGen lab generator reconnect\nAfter=NetworkManager.service\n[Service]\nType=oneshot\nWorkingDirectory=/home/nextgen/nextgen-lab-v1\nExecStart=/usr/bin/python3 -m lab.client_reconnect\nTimeoutStartSec=55\n')
    timer.write_text('[Unit]\nDescription=NextGen lab generator reconnect timer\n[Timer]\nOnBootSec=30\nOnUnitInactiveSec=30\nAccuracySec=1\n[Install]\nWantedBy=timers.target\n')
    run(['systemctl','daemon-reload']);run(['systemctl','enable','--now','nextgen-lab-reconnect.timer'])

def main():
    p=argparse.ArgumentParser();p.add_argument('--psk-file',required=True);p.add_argument('--activate',action='store_true');a=p.parse_args()
    if os.geteuid()!=0 or socket.gethostname() not in ('nextgen-pi1','nextgen-pi2','nextgen-pi3'):
        raise PermissionError('Run with sudo only on a verified generator')
    secret=Path(a.psk_file)
    if secret.stat().st_mode & 0o077:raise PermissionError('Secret file must be private (600)')
    password=secret.read_text().strip()
    if not 8<=len(password)<=63:raise ValueError('Invalid hotspot credential')
    if NAME not in profiles():
        run(['nmcli','connection','add','type','wifi','ifname','wlan0','con-name',NAME,'ssid','NextGen-Lab',
             'connection.autoconnect','yes','connection.autoconnect-priority','100','802-11-wireless.cloned-mac-address','permanent','802-11-wireless.powersave','2','802-11-wireless.band','bg',
             '802-11-wireless-security.key-mgmt','wpa-psk','802-11-wireless-security.psk',password,
             '802-11-wireless-security.proto','rsn','802-11-wireless-security.pmf','1',
             '802-11-wireless-security.pairwise','ccmp','802-11-wireless-security.group','ccmp','ipv4.method','auto','ipv6.method','disabled'])
    install_recovery()
    if a.activate:
        run(['systemd-run','--unit','nextgen-lab-join-once','--collect','--on-active=3','/usr/bin/nmcli','connection','up',NAME])
        print('Lab Wi-Fi activation scheduled in 3 seconds. Reconnect using the controller DHCP lease.')
    else:print('Client profile prepared; existing Wi-Fi remains active.')
if __name__=='__main__':main()
