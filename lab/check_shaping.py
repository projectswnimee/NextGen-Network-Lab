"""Actual kernel HTB check in disposable namespaces; never changes wlan0/eth0."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from .shaper import plan
from .common import utc,write_json

def main():
    if os.geteuid()!=0:raise PermissionError('sudo required for isolated network namespaces')
    output=Path(sys.argv[1]);output.mkdir(parents=True,exist_ok=False)
    token=str(os.getpid());a='nglab-a-'+token;b='nglab-b-'+token;v='ngv'+token;w='ngw'+token
    def run(args):return subprocess.run(args,check=True,capture_output=True,text=True).stdout
    before=run(['ip','-j','-4','route']);server=None;made=[]
    record=dict(utc=utc(),test='isolated_veth_kernel_shaping',real_generated_traffic=True,
                final_topology=False,cap_mbps=10,namespaces=[a,b],checks_passed=False)
    try:
        for ns in (a,b):run(['ip','netns','add',ns]);made.append(ns)
        run(['ip','link','add',v,'type','veth','peer','name',w])
        run(['ip','link','set',v,'netns',a]);run(['ip','link','set',w,'netns',b])
        for ns,dev,ip in ((a,v,'198.18.0.1/30'),(b,w,'198.18.0.2/30')):
            run(['ip','-n',ns,'link','set','lo','up']);run(['ip','-n',ns,'addr','add',ip,'dev',dev]);run(['ip','-n',ns,'link','set',dev,'up'])
        for command in plan(v,dict(command=2,sensor=2,bulk=5.9,default=.1)):
            run(['ip','netns','exec',a]+command)
        server=subprocess.Popen(['ip','netns','exec',b,'iperf','-s','-p','5001'],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
        time.sleep(.5)
        # Exercise the three UDP classes, including report traffic in the default class.
        run(['ip','netns','exec',a,'python3','-c',"import socket,time; s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); [(s.sendto(b'check'*16,('198.18.0.2',p)),time.sleep(.002)) for p in (5005,5006,5010) for _ in range(10)]"])
        client=run(['ip','netns','exec',a,'iperf','-c','198.18.0.2','-p','5001','-t','5','-y','C'])
        (output/'iperf-client.csv').write_text(client)
        stats=json.loads(run(['ip','netns','exec',a,'/usr/sbin/tc','-j','-s','class','show','dev',v]));write_json(output/'tc-classes.json',stats)
        summary=client.strip().splitlines()[-1].split(',');rate=int(summary[8])/1e6
        used={s['handle']:s.get('stats',{}).get('bytes',0) for s in stats if s.get('class')=='htb'}
        record.update(throughput_mbps=rate,class_bytes=used,checks_passed=8<=rate<=11 and all(used.get('1:'+x,0)>0 for x in ('10','20','30','40')))
    finally:
        if server:
            server.terminate()
            try:log,_=server.communicate(timeout=5)
            except subprocess.TimeoutExpired:server.kill();log,_=server.communicate()
            (output/'iperf-server.txt').write_text(log)
        for ns in reversed(made):run(['ip','netns','del',ns])
        record['host_routes_unchanged']=before==run(['ip','-j','-4','route'])
        record['checks_passed']=record['checks_passed'] and record['host_routes_unchanged']
        write_json(output/'validation.json',record)
    print(json.dumps(record))
    if not record['checks_passed']:raise SystemExit(1)
if __name__=='__main__':main()
