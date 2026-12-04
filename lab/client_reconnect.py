"""Rejoin the lab when its AP returns, while keeping ordinary Wi-Fi as fallback."""
import os
import socket
from .network import run
from .join import NAME

def main():
    if os.geteuid()!=0 or socket.gethostname() not in ('nextgen-pi1','nextgen-pi2','nextgen-pi3'):
        raise PermissionError('Generator recovery runs only on verified generators')
    if run(['nmcli','-g','GENERAL.CONNECTION','device','show','wlan0']).strip()==NAME:
        print('Lab connection already active');return
    ssids=run(['nmcli','-t','-f','SSID','device','wifi','list','ifname','wlan0','--rescan','yes']).splitlines()
    if 'NextGen-Lab' not in ssids:
        print('Lab hotspot unavailable; retaining current fallback connection');return
    run(['nmcli','--wait','40','connection','up',NAME]);print('Lab connection restored')
if __name__=='__main__':main()
