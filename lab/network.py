"""Guarded preparation of the final, isolated two-subnet testbed on C1.

No existing Wi-Fi profile is deleted. AP activation requires SSH over Ethernet.
Run --help first. Package installation and cable attachment are separate steps.
"""
import argparse
import getpass
import ipaddress
import json
import os
import socket
import subprocess
from pathlib import Path

AP='nextgen-lab-hotspot-v1';WIRED='nextgen-lab-wired-v1'
def run(args):return subprocess.run(args,check=True,capture_output=True,text=True).stdout
def addresses():return json.loads(run(['ip','-j','addr']))
def root():
    if os.geteuid()!=0:raise PermissionError('Run with sudo on the dedicated controller')
    if socket.gethostname()!='nextgen-pi4':raise ValueError('Controller hostname must be nextgen-pi4; refusing to reconfigure a generator')
def profiles():return run(['nmcli','-t','-f','NAME','connection','show']).splitlines()
def preflight():
    desired=[ipaddress.ip_network(n) for n in ('10.77.10.0/24','10.77.20.0/24')]
    for interface in addresses():
        for address in interface['addr_info']:
            if address.get('family')!='inet':continue
            net=ipaddress.ip_interface(address['local']+'/'+str(address['prefixlen'])).network
            if interface['ifname']=='lo':continue
            if any(net.overlaps(n) for n in desired) and address['local'] not in ('10.77.10.1','10.77.20.1'):
                raise ValueError('Proposed subnet overlaps an existing network: '+str(net))
    devices={i['ifname'] for i in addresses()}
    if not {'wlan0','eth0'}<=devices:raise ValueError('Expected wlan0 and eth0 are absent')

def wired():
    root();preflight()
    if WIRED in profiles():raise FileExistsError('Wired profile already exists; inspect instead of replacing it')
    run(['nmcli','connection','add','type','ethernet','ifname','eth0','con-name',WIRED,'connection.autoconnect','no','ipv4.method','manual','ipv4.addresses','10.77.20.1/24','ipv4.never-default','yes','ipv6.method','disabled'])
    print('Inactive Ethernet profile prepared. Connect the controller to the laptop, then activate this profile explicitly.')

def hotspot(psk_file=None):
    root();preflight()
    conn=os.environ.get('SSH_CONNECTION','').split()
    if len(conn)!=4 or conn[2]!='10.77.20.1' or conn[0]!='10.77.20.2':
        raise ValueError('Activate AP only through SSH from laptop 10.77.20.2 to controller Ethernet 10.77.20.1')
    if AP in profiles():raise FileExistsError('AP profile already exists; review it before changing anything')
    # A private lab router must not silently overwrite an existing firewall setup.
    if run(['nft','list','ruleset']).strip():raise ValueError('Existing nftables rules found; review forwarding compatibility first')
    if subprocess.run(['pgrep','-x','dnsmasq'],capture_output=True).returncode==0:raise ValueError('Existing dnsmasq process found; review instead of conflicting with it')
    for command in ('dnsmasq','nmcli','nft'):
        run(['sh','-c','command -v '+command])
    if psk_file:
        secret=Path(psk_file)
        if secret.stat().st_mode & 0o077:raise PermissionError('Secret file must have mode 600')
        password=secret.read_text().strip()
    else:password=getpass.getpass('New lab hotspot password (8-63 characters; stored only on controller): ')
    if not 8<=len(password)<=63:raise ValueError('Password length must be 8-63')
    run(['nmcli','connection','add','type','wifi','ifname','wlan0','con-name',AP,'ssid','NextGen-Lab','connection.autoconnect','no','802-11-wireless.mode','ap','802-11-wireless.band','bg','802-11-wireless.powersave','2','802-11-wireless-security.key-mgmt','wpa-psk','802-11-wireless-security.psk',password,'802-11-wireless-security.proto','rsn','802-11-wireless-security.pmf','1','802-11-wireless-security.pairwise','ccmp','802-11-wireless-security.group','ccmp','ipv4.method','manual','ipv4.addresses','10.77.10.1/24','ipv4.never-default','yes','ipv6.method','disabled'])
    config=Path('/etc/nextgen-lab-dnsmasq.conf')
    if config.exists():raise FileExistsError(str(config))
    config.write_text('interface=wlan0\nbind-dynamic\nport=0\ndhcp-range=10.77.10.100,10.77.10.150,255.255.255.0,1h\ndhcp-option=3,10.77.10.1\ndhcp-option=6\ndhcp-leasefile=/var/lib/misc/nextgen-lab.leases\n')
    run(['dnsmasq','--test','--conf-file='+str(config)])
    unit=Path('/etc/systemd/system/nextgen-lab-dhcp.service')
    if unit.exists():raise FileExistsError(str(unit))
    unit.write_text('[Unit]\nDescription=NextGen isolated lab DHCP\nAfter=NetworkManager.service\n[Service]\nExecStart=/usr/sbin/dnsmasq --keep-in-foreground --conf-file=/etc/nextgen-lab-dnsmasq.conf\nRestart=on-failure\n[Install]\nWantedBy=multi-user.target\n')
    run(['systemctl','daemon-reload'])
    old_forward=run(['sysctl','-n','net.ipv4.ip_forward']).strip()
    Path('/var/lib/nextgen-lab').mkdir(exist_ok=True)
    Path('/var/lib/nextgen-lab/previous-forwarding').write_text(old_forward)
    try:
        run(['nmcli','connection','up',AP]);run(['sysctl','-w','net.ipv4.ip_forward=1'])
        run(['systemctl','start','nextgen-lab-dhcp'])
    except Exception:
        run(['sysctl','-w','net.ipv4.ip_forward='+old_forward])
        raise
    print('Lab AP active. No Internet/NAT is configured. Verify DHCP, routes, forwarding and return route before traffic.')

def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['plan','prepare-wired','activate-ap']);p.add_argument('--psk-file');a=p.parse_args()
    if a.action=='plan':print(json.dumps(dict(controller='nextgen-pi4',wifi='wlan0: 10.77.10.1/24',ethernet='eth0: 10.77.20.1/24',laptop='10.77.20.2/24, no default gateway',laptop_return_route='10.77.10.0/24 via 10.77.20.1',ssid='NextGen-Lab',status='PREPARED ONLY; physical verification required'),indent=2))
    elif a.action=='prepare-wired':wired()
    else:hotspot(a.psk_file)
if __name__=='__main__':main()
