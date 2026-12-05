"""Read-only Pi health sampling. A missing sample is not a healthy sample."""
import argparse
import concurrent.futures
import json
import subprocess
import time
from pathlib import Path
from .common import utc,write_json

REMOTE = "python3 -c " + __import__('shlex').quote('''import json,socket,subprocess,time
def run(*args):return subprocess.check_output(args,text=True,timeout=5).strip()
print(json.dumps(dict(device_id=socket.gethostname(),throttled=run('vcgencmd','get_throttled'),temperature=run('vcgencmd','measure_temp'),uptime_s=float(open('/proc/uptime').read().split()[0]))))''')

def sample(host,key):
    result=dict(host=host,observed_utc=utc(),observer_mono_ns=time.monotonic_ns(),reachable=False)
    try:
        command=['ssh.exe','-T','-i',str(key),'-o','BatchMode=yes','-o','IdentitiesOnly=yes',
                 '-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=3','nextgen@'+host,REMOTE]
        response=subprocess.run(command,stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=9,check=True)
        data=json.loads(response.stdout);flags=int(data['throttled'].split('=')[1],16)
        result.update(data,reachable=True,flags=flags,current_flags=flags&15,historical_flags=(flags>>16)&15)
    except (OSError,ValueError,KeyError,subprocess.SubprocessError) as exc:
        result['error']=str(exc)
    return result

def sweep(hosts,key):
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(hosts)) as pool:
        return list(pool.map(lambda host:sample(host,key),hosts))

def assess(rows,hosts):
    issues=[];baseline={};seen=set();last_uptime={}
    for r in rows:
        host=r['host'];seen.add(host)
        if not r.get('reachable'):
            issues.append(dict(host=host,reason='unreachable',utc=r['observed_utc']));continue
        if r['current_flags']:
            issues.append(dict(host=host,reason='current_power_or_throttle_flags',flags=r['flags'],utc=r['observed_utc']))
        if host not in baseline:baseline[host]=r['historical_flags']
        elif r['historical_flags']!=baseline[host]:
            issues.append(dict(host=host,reason='historical_flags_changed_during_run',utc=r['observed_utc']))
        if r['uptime_s']<last_uptime.get(host,0):
            issues.append(dict(host=host,reason='reboot_during_run',utc=r['observed_utc']))
        last_uptime[host]=r['uptime_s']
    for host in set(hosts)-seen:issues.append(dict(host=host,reason='no_health_samples'))
    return dict(accepted=not issues,issues=issues,expected_hosts=list(hosts),
                limitation='Periodic firmware samples; a clean result does not prove absence of every transient electrical event.')

def watch(hosts,key,path,stop,interval=5):
    with Path(path).open('x',encoding='utf-8') as output:
        while True:
            for row in sweep(hosts,key):output.write(json.dumps(row)+'\n')
            output.flush()
            if stop.wait(interval):break

def main():
    p=argparse.ArgumentParser();p.add_argument('--hosts',nargs='+',required=True);p.add_argument('--key',required=True);p.add_argument('--output',required=True)
    a=p.parse_args();rows=sweep(a.hosts,a.key);report=dict(samples=rows,**assess(rows,a.hosts));write_json(a.output,report)
    print(json.dumps(report,indent=2))
    if not report['accepted']:raise SystemExit(1)

if __name__=='__main__':main()
