"""Windows launcher for the real routed testbed. Sudo password stays in memory."""
import argparse
import datetime
import getpass
import json
import shlex
import subprocess
import sys
import time
import zipfile
from pathlib import Path
from .common import write_json,load_config,file_hash
from .pilot import ROOT
from .validate_controller import validate

def main():
    p=argparse.ArgumentParser();p.add_argument('--hosts',nargs='+',required=True);p.add_argument('--controller',default='10.77.20.1')
    p.add_argument('--receiver',default='10.77.20.2');p.add_argument('--duration',type=int,default=15)
    p.add_argument('--policy',choices=['fixed','reactive'],default='reactive');p.add_argument('--threshold-ms',type=float,default=150)
    p.add_argument('--key',required=True);p.add_argument('--iperf',required=True);a=p.parse_args()
    if not 1<=a.duration<=600:raise ValueError('Use 1-600 second pilot runs')
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    run_id='ROUTED_'+a.policy.upper()+'_'+stamp
    ssh=['ssh.exe','-T','-i',a.key,'-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=8','-o','ServerAliveInterval=5','-o','ServerAliveCountMax=3']
    scp=['scp.exe','-i',a.key,'-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes']
    def remote(host,command):return subprocess.run(ssh+['nextgen@'+host,command],stdin=subprocess.DEVNULL,check=True,capture_output=True,text=True,timeout=15).stdout
    devices=[remote(host,'hostname').strip() for host in a.hosts]
    if any(d not in ('nextgen-pi1','nextgen-pi2','nextgen-pi3') for d in devices):raise ValueError('Unknown generator identity')
    if remote(a.controller,'hostname').strip()!='nextgen-pi4':raise ValueError('Unknown controller identity')
    cfg=json.loads((ROOT/'traffic/pilot-template.json').read_text())
    cfg.update(run_id=run_id,receiver_host=a.receiver,report_host='10.77.10.1',duration_s=a.duration,
               controller_policy=a.policy,controller_threshold_ms=a.threshold_ms,
               layout=f'{len(a.hosts)} generator(s) -> Pi4 C1 hotspot/router with HTB {a.policy} -> Ethernet -> Windows receiver')
    if a.threshold_ms!=150:cfg['validation_purpose']='Non-default engineering threshold; not approved research tuning or evidence of performance gain'
    config=ROOT/'traffic/runs'/(run_id+'.json');write_json(config,cfg);load_config(config)
    package=ROOT/'traffic/runs'/(run_id+'-controller.zip')
    with zipfile.ZipFile(package,'x',zipfile.ZIP_DEFLATED) as archive:
        for f in (ROOT/'lab').glob('*.py'):archive.write(f,'lab/'+f.name)
    subprocess.run(scp+[str(package),'nextgen@'+a.controller+':nextgen-lab-v1/controller-source.zip'],check=True,capture_output=True)
    remote(a.controller,'cd ~/nextgen-lab-v1 && python3 -m zipfile -e controller-source.zip .')
    password=getpass.getpass('Controller sudo password (used for this run only): ')
    session_seconds=a.duration+45
    argv=['sudo','-S','-p','LAB_SUDO_PASSWORD: ','systemd-run','--quiet','--collect','--wait','--pipe',
          '--unit','nextgen-lab-'+run_id.lower(),'--property','RuntimeMaxSec='+str(session_seconds+15),
          '--working-directory=/home/nextgen/nextgen-lab-v1','/usr/bin/python3','-m','lab.control_runtime',
          '--run-id',run_id,'--devices',*devices,'--sources',*a.hosts,'--root','results/controller','--duration',str(session_seconds),
          '--policy',a.policy,'--threshold-ms',str(a.threshold_ms),'--apply']
    controller_dir=ROOT/'results/controller'/run_id;controller_dir.mkdir(parents=True,exist_ok=False)
    with (controller_dir/'launch.log').open('x') as output:
        process=subprocess.Popen(ssh+['nextgen@'+a.controller,shlex.join(argv)],stdin=subprocess.PIPE,stdout=output,stderr=subprocess.STDOUT,text=True)
        process.stdin.write(password+'\n');process.stdin.flush();process.stdin.close();password=None
        deadline=time.monotonic()+12
        while time.monotonic()<deadline and process.poll() is None:
            if remote(a.controller,'test -f ~/nextgen-lab-v1/results/controller/'+run_id+'/ready.json && echo ready || true').strip()=='ready':break
            time.sleep(.2)
        else:raise RuntimeError('Controller did not become ready; inspect launch.log')
        try:
            traffic=subprocess.run([sys.executable,'-m','lab.pilot','--config',str(config),'--hosts',*a.hosts,'--key',a.key,'--iperf',a.iperf],cwd=ROOT)
        finally:process.wait(timeout=session_seconds+20)
    subprocess.run(scp+['-r','nextgen@'+a.controller+':nextgen-lab-v1/results/controller/'+run_id+'/.',str(controller_dir)],check=True,capture_output=True)
    report=validate(controller_dir);write_json(controller_dir/'validation.json',report)
    write_json(controller_dir/'checksums.json',{str(f.relative_to(controller_dir)):file_hash(f) for f in controller_dir.iterdir() if f.is_file() and f.name!='checksums.json'})
    print(json.dumps(dict(run_id=run_id,traffic_ok=traffic.returncode==0,controller_ok=report['checks_passed'],directory=str(ROOT/'results/raw'/run_id))),flush=True)
    if process.returncode or traffic.returncode or not report['checks_passed']:raise SystemExit(1)
if __name__=='__main__':main()
