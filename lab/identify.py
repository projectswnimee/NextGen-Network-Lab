"""Temporarily identify a verified Pi using only its green ACT LED."""
import argparse
import os
import re
import socket
import time
from pathlib import Path

def main():
    p=argparse.ArgumentParser();p.add_argument('--seconds',type=float,default=90);a=p.parse_args()
    if os.geteuid()!=0 or socket.gethostname() not in ('nextgen-pi1','nextgen-pi2','nextgen-pi3','nextgen-pi4'):raise PermissionError('Verified Pi and sudo required')
    if not 1<=a.seconds<=180:raise ValueError('Identification duration must be bounded')
    led=Path('/sys/class/leds/ACT');original=re.search(r'\[([^]]+)\]',(led/'trigger').read_text()).group(1)
    try:
        (led/'trigger').write_text('none');end=time.monotonic()+a.seconds
        print(socket.gethostname()+': three green flashes, then a pause',flush=True)
        while time.monotonic()<end:
            for _ in range(3):
                (led/'brightness').write_text('1');time.sleep(.15);(led/'brightness').write_text('0');time.sleep(.15)
            time.sleep(.9)
    finally:(led/'trigger').write_text(original)
if __name__=='__main__':main()
