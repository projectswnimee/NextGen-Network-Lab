"""Read-only laptop dashboard, bound to loopback; does not control hardware."""
import argparse
import json
import shlex
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path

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
    a=p.parse_args();state=dict(connected=False,error='Waiting for first controller sample');lock=threading.Lock();stop=threading.Event()
    def poll():
        while not stop.is_set():
            try:result=dict(connected=True,**snapshot(a.controller,a.key))
            except Exception as exc:result=dict(connected=False,error=str(exc))
            with lock:state.clear();state.update(result)
            stop.wait(2)
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path=='/api/status':
                with lock:body=json.dumps(state).encode()
                mime='application/json'
            elif self.path in ('/','/index.html'):
                body=Path(__file__).with_name('dashboard.html').read_bytes();mime='text/html; charset=utf-8'
            else:self.send_error(404);return
            self.send_response(200);self.send_header('Content-Type',mime);self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
        def log_message(self,*args):pass
    thread=threading.Thread(target=poll,daemon=True);thread.start();server=ThreadingHTTPServer(('127.0.0.1',a.port),Handler)
    print('Read-only live dashboard: http://127.0.0.1:'+str(a.port),flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:stop.set();server.server_close();thread.join(10)

if __name__=='__main__':main()
