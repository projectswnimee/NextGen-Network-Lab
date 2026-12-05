"""UDP command echo, sensor receiver and RTT collector. No third-party dependencies."""
import argparse
import heapq
import json
import selectors
import signal
import socket
import time
from pathlib import Path
from .common import CsvLog, MAX_DATAGRAM, decode, encode, local_info, utc, write_json

BASE = ['schema_version','fixture','run_id','device_id','observer_id','service']

def serve(bind, ports, root, allowed_sources=(), observer=None, ready=None,
          duration=0, fixture_delay_ms=0, fixture_drop_every=0, stop_event=None):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    observer = observer or socket.gethostname()
    selection = selectors.DefaultSelector()
    logs, reports, delayed = {}, {}, []
    counts = dict(command=0,sensor=0,rtt_report=0,invalid=0,rejected_source=0,send_errors=0)
    stopped = False
    def finish(*_):
        nonlocal stopped
        stopped = True
    if stop_event is None:
        signal.signal(signal.SIGINT, finish)
        signal.signal(signal.SIGTERM, finish)
    def log(run, service, fields, row):
        key = (run, service)
        if key not in logs:
            logs[key] = CsvLog(root / run / (service+'.csv'), fields)
        logs[key].add(row)
    try:
        for service in ('command','sensor','rtt_report'):
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.bind((bind, ports[service]))
            sock.setblocking(False)
            selection.register(sock, selectors.EVENT_READ, service)
        write_json(root/'receiver_session.json', dict(**local_info(),bind=bind,ports=ports,
                   allowed_sources=list(allowed_sources),fixture_delay_ms=fixture_delay_ms,
                   fixture_drop_every=fixture_drop_every))
        if ready:
            write_json(ready, dict(ready=True,bind=bind,ports=ports,pid=__import__('os').getpid()))
        print(json.dumps(dict(receiver='ready',bind=bind,ports=ports)), flush=True)
        start = time.monotonic()
        while not stopped and not (stop_event and stop_event.is_set()):
            if duration and time.monotonic()-start >= duration:
                break
            for key,_ in selection.select(.01):
                sock, service = key.fileobj, key.data
                for _ in range(128):
                    try:
                        raw, peer = sock.recvfrom(MAX_DATAGRAM+1)
                    except BlockingIOError:
                        break
                    now_ns = time.monotonic_ns()
                    if allowed_sources and peer[0] not in allowed_sources:
                        counts['rejected_source'] += 1
                        continue
                    try:
                        obj = decode(raw,service)
                        if (fixture_delay_ms or fixture_drop_every) and not obj['fixture']:
                            raise ValueError('Fault injection only allowed for fixtures')
                        row = {**obj,'observer_id':observer,'receive_mono_ns':now_ns,'peer_ip':peer[0]}
                        if service == 'command':
                            fields = BASE+['seq','receive_mono_ns','payload_bytes','peer_ip']
                            row['payload_bytes'] = len(obj.get('payload','').encode())
                            log(obj['run_id'],'command_received',fields,row)
                            if not fixture_drop_every or (obj['seq']+1)%fixture_drop_every:
                                ack = dict(schema_version=1, fixture=obj['fixture'],run_id=obj['run_id'],
                                           device_id=obj['device_id'],service='command',seq=obj['seq'],
                                           message_type='ack',ack_sender_id=observer)
                                heapq.heappush(delayed,(time.monotonic()+fixture_delay_ms/1000,
                                                      now_ns,sock,peer,encode(ack)))
                        elif service == 'sensor':
                            row['payload_bytes'] = len(obj.get('payload','').encode())
                            log(obj['run_id'],'sensor_received',BASE+['seq','receive_mono_ns','payload_bytes','peer_ip'],row)
                        else:
                            if type(obj.get('report_seq')) is not int or obj['report_seq'] < 0:
                                raise ValueError('Invalid report sequence')
                            for field in ('window_ack_count','sent_total','on_time_total','late_total','timeout_total','pending_total'):
                                if type(obj.get(field)) is not int or obj[field] < 0:
                                    raise ValueError('Invalid report count')
                            if obj['sent_total'] != sum(obj[f] for f in ('on_time_total','late_total','timeout_total','pending_total')):
                                raise ValueError('Inconsistent report totals')
                            for field in ('window_rtt_mean_ms','window_rtt_p95_ms','last_valid_ack_age_ms'):
                                val=obj.get(field)
                                if val is not None and (type(val) not in (int,float) or not __import__('math').isfinite(val) or val<0):
                                    raise ValueError('Invalid report metric')
                            if not obj['window_ack_count'] and any(obj.get(f) is not None for f in ('window_rtt_mean_ms','window_rtt_p95_ms')):
                                raise ValueError('Empty window must have null metrics')
                            if 'new_acks' in obj:
                                samples=obj['new_acks']
                                if not isinstance(samples,list) or len(samples)>128:
                                    raise ValueError('Invalid ACK batch')
                                seen=set()
                                for sample in samples:
                                    if not isinstance(sample,dict):raise ValueError('Invalid ACK sample object')
                                    seq=sample.get('seq');rtt=sample.get('rtt_ms')
                                    if type(seq) is not int or seq<0 or seq in seen or type(rtt) not in (int,float) or not __import__('math').isfinite(rtt) or rtt<0:
                                        raise ValueError('Invalid ACK sample')
                                    seen.add(seq)
                            run = obj['run_id']
                            if run not in reports:
                                (root/run).mkdir(parents=True,exist_ok=True)
                                reports[run]=(root/run/'rtt_reports.jsonl').open('x',encoding='utf-8')
                            enriched={**obj,'collector_id':observer,'collector_receive_mono_ns':now_ns,'received_utc':utc()}
                            reports[run].write(json.dumps(enriched,allow_nan=False)+'\n');reports[run].flush()
                            write_json(root/run/'latest_rtt.json',enriched)
                        counts[service] += 1
                    except (ValueError,TypeError,KeyError,UnicodeError,json.JSONDecodeError):
                        counts['invalid'] += 1
            while delayed and delayed[0][0]<=time.monotonic():
                _,_,sock,peer,raw=heapq.heappop(delayed)
                try: sock.sendto(raw,peer)
                except OSError: counts['send_errors']+=1
    finally:
        for key in list(selection.get_map().values()):
            selection.unregister(key.fileobj);key.fileobj.close()
        selection.close()
        for item in logs.values(): item.close()
        for item in reports.values(): item.close()
        write_json(root/'receiver_final.json',dict(counts=counts,stopped_utc=utc(),pending_delayed_acks=len(delayed)))
    return counts

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--bind',default='127.0.0.1');p.add_argument('--command-port',type=int,default=5005)
    p.add_argument('--sensor-port',type=int,default=5006);p.add_argument('--report-port',type=int,default=5010)
    p.add_argument('--root',required=True);p.add_argument('--ready');p.add_argument('--duration',type=float,default=0)
    p.add_argument('--allow-source',action='append',default=[])
    p.add_argument('--fixture-delay-ms',type=float,default=0);p.add_argument('--fixture-drop-every',type=int,default=0)
    a=p.parse_args()
    serve(a.bind,dict(command=a.command_port,sensor=a.sensor_port,rtt_report=a.report_port),a.root,
          a.allow_source,ready=a.ready,duration=a.duration,fixture_delay_ms=a.fixture_delay_ms,fixture_drop_every=a.fixture_drop_every)

if __name__=='__main__': main()
