"""Deploy, run and collect an explicitly labelled two-board Wi-Fi pilot from Windows."""
import argparse
import concurrent.futures
import json
import shlex
import socket
import subprocess
import sys
import threading
import time
import zipfile
from pathlib import Path
from .common import load_config,utc,write_json,file_hash
from .receiver import serve
from .controller import monitor
from .summarize import summarize

ROOT=Path(__file__).resolve().parents[1]

def main():
    p=argparse.ArgumentParser();p.add_argument('--config',required=True);p.add_argument('--hosts',nargs='+',required=True)
    p.add_argument('--key',required=True);p.add_argument('--iperf',required=True);a=p.parse_args()
    cfg=load_config(a.config);run_id=cfg['run_id'];key=str(Path(a.key).resolve())
    if cfg['fixture']:raise ValueError('Pilot runner is for real measurements only')
    directory=ROOT/'results/raw'/run_id
    directory.mkdir(parents=True,exist_ok=False)
    write_json(directory/'config.json',cfg)
    ssh=['ssh.exe','-T','-i',key,'-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=8','-o','ServerAliveInterval=5','-o','ServerAliveCountMax=3']
    scp=['scp.exe','-i',key,'-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=8']
    def remote(host,command,timeout=30):
        return subprocess.run(ssh+['nextgen@'+host,command],stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=timeout,check=True).stdout
    package=directory/'source.zip'
    with zipfile.ZipFile(package,'x',zipfile.ZIP_DEFLATED) as archive:
        for file in sorted((ROOT/'lab').glob('*.py')):archive.write(file,'lab/'+file.name)
    metadata={};run_command='cd ~/nextgen-lab-v1 && '
    for host in a.hosts:
        info=json.loads(remote(host,"python3 -c "+shlex.quote("import socket,json,platform; print(json.dumps(dict(hostname=socket.gethostname(),python=platform.python_version())))")))
        metadata[host]=info
        remote(host,'mkdir -p ~/nextgen-lab-v1')
        subprocess.run(scp+[str(package),'nextgen@'+host+':nextgen-lab-v1/source.zip'],check=True,capture_output=True)
        remote(host,run_command+"python3 -m zipfile -e source.zip .")
        subprocess.run(scp+[str(Path(a.config).resolve()),'nextgen@'+host+':nextgen-lab-v1/'+run_id+'.json'],check=True,capture_output=True)
    write_json(directory/'hosts.json',metadata)
    stop=threading.Event();ready=directory/'receiver-ready.json';errors=[]
    def receiver():
        try:serve('0.0.0.0',cfg['ports'],directory/'receiver',a.hosts,ready=ready,stop_event=stop)
        except Exception as exc:errors.append(str(exc));stop.set()
    thread=threading.Thread(target=receiver);thread.start()
    deadline=time.monotonic()+5
    while not ready.exists() and not stop.is_set() and time.monotonic()<deadline:time.sleep(.02)
    if not ready.exists():stop.set();thread.join();raise RuntimeError('Receiver failed: '+str(errors))
    bulk_log=(directory/'bulk_receiver.csv').open('x',encoding='utf-8')
    bulk_err=(directory/'bulk_receiver_stderr.txt').open('x',encoding='utf-8')
    server=subprocess.Popen([a.iperf,'-s','-p',str(cfg['ports']['bulk']),'-i','1','-y','C'],stdout=bulk_log,stderr=bulk_err)
    controller=None
    if cfg['report_host']==cfg['receiver_host']:
        controller=threading.Thread(target=monitor,args=(directory/'receiver',run_id,[i['hostname'] for i in metadata.values()],directory/'controller-decisions.jsonl',stop));controller.start()
    statuses={}
    try:
        time.sleep(.5)
        if server.poll() is not None:raise RuntimeError('iperf server failed to start')
        def work(host,service):
            out=remote(host,run_command+'python3 -m lab.client --config '+shlex.quote(run_id+'.json')+' --root results/raw --service '+service,timeout=cfg['duration_s']+45)
            return out
        with concurrent.futures.ThreadPoolExecutor(max_workers=3*len(a.hosts)) as pool:
            jobs={pool.submit(work,h,s):(h,s) for h in a.hosts for s in ('command','sensor','bulk')}
            for future in concurrent.futures.as_completed(jobs):
                host,service=jobs[future]
                try:out=future.result();statuses[host+'/'+service]={'ok':True,'stdout':out}
                except Exception as exc:statuses[host+'/'+service]={'ok':False,'error':str(exc),'stderr':getattr(exc,'stderr',None)}
                print(json.dumps(dict(host=host,service=service,**statuses[host+'/'+service])),flush=True)
        time.sleep(1)
    finally:
        stop.set();thread.join(5)
        if controller:controller.join(5)
        # iperf2 flushes completed connection summaries before this process is stopped.
        server.terminate()
        try:server.wait(5)
        except subprocess.TimeoutExpired:server.kill();server.wait()
        bulk_log.close();bulk_err.close()
        write_json(directory/'execution.json',dict(utc=utc(),statuses=statuses,receiver_errors=errors,layout=cfg.get('layout',f'{len(a.hosts)} Pi4 sender(s) and Windows receiver on existing Wi-Fi; local decisions observed, not applied'),controller_host=cfg['report_host']))
    collected=directory/'senders';collected.mkdir()
    for host,info in metadata.items():
        subprocess.run(scp+['-r','nextgen@'+host+':nextgen-lab-v1/results/raw/'+run_id+'/'+info['hostname'],str(collected)],check=True,capture_output=True)
    # Reconciliation expects <root>/<run_id>/<device>.
    temp_root=directory/'collected';(temp_root/run_id).mkdir(parents=True)
    for folder in collected.iterdir():folder.rename(temp_root/run_id/folder.name)
    collected.rmdir()
    report=summarize(temp_root,directory/'receiver',run_id)
    report['accounting_checks_passed']=report['checks_passed']
    report['execution_ok']=bool(statuses) and all(s['ok'] for s in statuses.values()) and not errors
    report['checks_passed'] &= report['execution_ok']
    write_json(directory/'validation.json',report)
    write_json(directory/'checksums.json',{str(f.relative_to(directory)):file_hash(f) for f in directory.rglob('*') if f.is_file() and f.name!='checksums.json'})
    print(json.dumps(dict(run_id=run_id,checks_passed=report['checks_passed'],directory=str(directory))),flush=True)
    if not report['checks_passed'] or not all(s['ok'] for s in statuses.values()):raise SystemExit(1)

if __name__=='__main__':main()
