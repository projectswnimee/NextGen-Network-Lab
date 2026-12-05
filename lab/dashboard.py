"""Loopback dashboard with verified SSH status and optional bounded traffic runs."""
import argparse
import json
import shlex
import subprocess
import threading
import time
import secrets
import hmac
import getpass
import uuid
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from . import health
from .common import utc,write_json
from .pilot import ROOT

HOSTS={'nextgen-pi1':'10.77.10.110','nextgen-pi2':'10.77.10.124','nextgen-pi3':'10.77.10.142','nextgen-pi4':'10.77.20.1'}

def authorized_request(host,origin,token,expected,port,mutation=False):
    allowed={'127.0.0.1:'+str(port),'localhost:'+str(port)}
    return host in allowed and (not mutation or (origin=='http://'+host and hmac.compare_digest(token or '',expected)))

class RunControl:
    def __init__(self,key,iperf,model,password=None,runner=None):
        self.key=key;self.iperf=iperf;self.model=model;self.password=password;self.runner=runner
        self.lock=threading.Lock();self.nodes=[];self.checked=0;self.job=None
        self.token=secrets.token_urlsafe(32)
    def update_nodes(self,rows):
        nodes=[]
        for row in rows:
            expected=next((d for d,h in HOSTS.items() if h==row['host']),None)
            connected=bool(row.get('reachable') and row.get('device_id')==expected)
            nodes.append(dict(device_id=expected,host=row['host'],connected=connected,
                current_flags=row.get('current_flags'),throttled=row.get('throttled'),temperature=row.get('temperature'),checked_utc=utc()))
        with self.lock:self.nodes=nodes;self.checked=time.monotonic()
    def status(self):
        with self.lock:
            age=time.monotonic()-self.checked if self.checked else None
            ready=bool(age is not None and age<20 and len(self.nodes)==4 and all(n['connected'] and n['current_flags']==0 for n in self.nodes))
            return dict(nodes=list(self.nodes),ssh_check_age_s=age,ready=ready,run_controls_enabled=self.password is not None,
                job=dict(self.job) if self.job else None,csrf_token=self.token,model_available=bool(self.model and Path(self.model).is_file()))
    def start(self,request):
        if not isinstance(request,dict) or set(request)!={'profile','policy','duration_s'}:raise ValueError('Choose profile, policy and duration')
        profile=request['profile'];policy=request['policy'];duration=request['duration_s']
        if profile not in ('light','mixed','burst','video') or policy not in ('fixed','reactive','ml','adaptive') or type(duration) is not int or not 10<=duration<=60:raise ValueError('Invalid run settings')
        if profile!='video' and policy=='adaptive':raise ValueError('Adaptive is a video policy')
        if profile=='video' and policy=='reactive':raise ValueError('Choose a video policy')
        if self.password is None:raise ValueError('Restart dashboard with --enable-runs to enable traffic controls')
        if not self.status()['ready']:raise ValueError('All four verified SSH connections and clear current power flags are required')
        if policy=='ml' and profile!='video' and not self.status()['model_available']:raise ValueError('Frozen experimental model is unavailable')
        if profile=='video' and (not hasattr(self,'video') or not self.video.status()['assets_available']):raise ValueError('Video assets are unavailable')
        if profile=='video' and policy=='ml' and not self.video.status()['video_model_available']:raise ValueError('Video demand model unavailable')
        with self.lock:
            if self.job and self.job['state']=='running':raise ValueError('A run is already active')
            run_id='DASH_'+policy.upper()+'_'+time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_'+uuid.uuid4().hex[:6]
            self.job=dict(run_id=run_id,state='running',started_utc=utc(),profile=profile,policy=policy,duration_s=duration,message='Preparing hardware and receivers; then generating traffic')
        thread=threading.Thread(target=self._run,args=(run_id,request),daemon=False);thread.start()
        return dict(run_id=run_id)
    def _run(self,run_id,request):
        from .routed import main as routed
        args=['--hosts',HOSTS['nextgen-pi1'],HOSTS['nextgen-pi2'],HOSTS['nextgen-pi3'],'--run-id',run_id,
              '--policy',request['policy'],'--duration',str(request['duration_s']),'--key',self.key,'--iperf',self.iperf,
              '--config-template',str(ROOT/'traffic/profiles'/(request['profile']+'.json'))]
        if request['policy']=='ml':args+=['--model',str(self.model)]
        try:
            result=self.video.run(run_id,request['duration_s'],request['policy']) if request['profile']=='video' else (self.runner or routed)(args,password=self.password)
            update=dict(state='complete',message='Traffic finished; logs collected and traffic/controller/health checks passed',result=result)
        except (Exception,SystemExit) as exc:
            # Full diagnostic stays in local evidence, not in a browser traceback.
            update=dict(state='failed',message='Run failed; preserve and inspect its local evidence')
            write_json(ROOT/'results/dashboard-errors'/(run_id+'.json'),dict(run_id=run_id,error=str(exc),utc=utc()))
        with self.lock:self.job.update(update,finished_utc=utc())

SNAPSHOT = '''import json,time
from pathlib import Path
root=Path('results/controller')
dirs=sorted((p for p in root.glob('*') if p.is_dir() and (p/'controller_manifest.json').exists()),key=lambda p:p.stat().st_mtime)
out=dict(controller_mono_ns=time.monotonic_ns(),run=None)
if dirs:
 p=dirs[-1];out['run']=json.loads((p/'controller_manifest.json').read_text());out['reports']={}
 for name in ('telemetry','decisions','predictions','rtt_reports'):
  f=p/(name+'.jsonl');rows=[]
  if f.exists():
   with f.open('rb') as source:
    source.seek(max(0,f.stat().st_size-65536));data=source.read().decode(errors='replace')
   for line in data.splitlines():
    try:rows.append(json.loads(line))
    except ValueError:pass
  if name=='rtt_reports':
   for r in rows:out['reports'][r['device_id']]=r
  elif name=='predictions':
   out[name]={r['device_id']:r for r in rows[-12:]}
  else:out[name]=rows[-1] if rows else None
print(json.dumps(out))
'''

def snapshot(controller,key):
    command=['ssh.exe','-T','-i',key,'-o','BatchMode=yes','-o','IdentitiesOnly=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=3',
        'nextgen@'+controller,'cd ~/nextgen-lab-v1 && python3 -c '+shlex.quote(SNAPSHOT)]
    result=subprocess.run(command,stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=8,check=True)
    return json.loads(result.stdout)

def main():
    p=argparse.ArgumentParser();p.add_argument('--controller',default='10.77.20.1');p.add_argument('--key',required=True);p.add_argument('--port',type=int,default=8765)
    p.add_argument('--enable-runs',action='store_true');p.add_argument('--iperf',default=str(Path.home()/'Downloads/iperf-2.2.1-win64.exe'))
    p.add_argument('--model',default=str(ROOT/'results/study/experimental-rtt-20261205-v2/model/model.json'))
    a=p.parse_args();state=dict(connected=False,error='Waiting for first controller sample');lock=threading.Lock();stop=threading.Event()
    if a.enable_runs and a.controller!=HOSTS['nextgen-pi4']:raise ValueError('Traffic controls require the verified lab controller')
    control=RunControl(a.key,a.iperf,a.model,getpass.getpass('Controller sudo password (memory only; never entered in the webpage): ') if a.enable_runs else None)
    from .video_demo import VideoDemo
    control.video=VideoDemo(a.key,control.password)
    def check_nodes():
        while not stop.is_set():
            control.update_nodes(health.sweep(list(HOSTS.values()),a.key));stop.wait(5)
    def poll():
        while not stop.is_set():
            try:result=dict(connected=True,**snapshot(a.controller,a.key))
            except Exception as exc:result=dict(connected=False,error=str(exc))
            with lock:state.clear();state.update(result)
            stop.wait(2)
    class Handler(BaseHTTPRequestHandler):
        def local_request(self,mutation=False):
            return authorized_request(self.headers.get('Host',''),self.headers.get('Origin'),self.headers.get('X-Lab-Token'),control.token,a.port,mutation)
        def respond(self,code,value):
            body=json.dumps(value).encode();self.send_response(code);self.send_header('Content-Type','application/json');self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
        def do_POST(self):
            if not self.local_request(True):self.respond(403,dict(error='Local page authorization required'));return
            if self.path!='/api/run':self.respond(404,dict(error='Unknown action'));return
            try:
                length=int(self.headers.get('Content-Length','0'))
                if not 0<length<=2048:raise ValueError('Invalid request size')
                with lock:observed_run=state.get('run') or {}
                own_job=control.status()['job'] or {}
                if observed_run and not observed_run.get('complete') and observed_run.get('run_id')!=own_job.get('run_id'):raise ValueError('Another controller experiment is active')
                result=control.start(json.loads(self.rfile.read(length)));self.respond(202,result)
            except (ValueError,TypeError):self.respond(400,dict(error='Run could not start. Check SSH/power status, run settings and whether another run is active.'))
        def do_GET(self):
            if not self.local_request():self.respond(403,dict(error='Use the local dashboard address'));return
            if self.path.startswith('/api/video/panel/'):
                try:
                    stream=int(self.path.split('/')[-1].split('?')[0]);rx=control.video.rx
                    if stream not in (1,2,3) or rx is None:raise ValueError('No video observation')
                    body=rx.panel(stream);mime='image/jpeg'
                except (ValueError,TypeError):self.respond(404,dict(error='No video observation'));return
                self.send_response(200);self.send_header('Content-Type',mime);self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body);return
            if self.path=='/api/video/status':
                response=control.video.status();response.update(control.status())
                with lock:observed_run=state.get('run') or {}
                response['external_run_active']=bool(observed_run and not observed_run.get('complete') and observed_run.get('run_id')!=(response.get('job') or {}).get('run_id'))
                self.respond(200,response);return
            if self.path.startswith('/video/reference/'):
                try:
                    stream=int(self.path.split('/')[-1].split('.')[0])
                    if stream not in (1,2,3):raise ValueError()
                    body=(control.video.assets/str(stream)/'reference.mp4').read_bytes()
                except (ValueError,OSError):self.send_error(404);return
                self.send_response(200);self.send_header('Content-Type','video/mp4');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body);return
            if self.path=='/api/status':
                with lock:response=dict(state)
                response.update(control.status())
                response['profiles']={name:json.loads((ROOT/'traffic/profiles'/(name+'.json')).read_text()) for name in ('light','mixed','burst')}
                body=json.dumps(response).encode()
                mime='application/json'
            elif self.path in ('/','/index.html','/video','/traffic'):
                body=Path(__file__).with_name('dashboard.html' if self.path=='/traffic' else 'video_dashboard.html').read_bytes();mime='text/html; charset=utf-8'
            else:self.send_error(404);return
            self.send_response(200);self.send_header('Content-Type',mime);self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
        def log_message(self,*args):pass
    thread=threading.Thread(target=poll,daemon=True);thread.start();node_thread=threading.Thread(target=check_nodes,daemon=True);node_thread.start();server=ThreadingHTTPServer(('127.0.0.1',a.port),Handler)
    print('Local dashboard: http://127.0.0.1:'+str(a.port),flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:stop.set();server.server_close();thread.join(10)

if __name__=='__main__':main()
