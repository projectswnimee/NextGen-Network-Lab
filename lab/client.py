import argparse
import collections
import csv
import json
import selectors
import signal
import socket
import subprocess
import time
from pathlib import Path
from .common import CsvLog, decode, encode, file_hash, load_config, local_info, outcome, packet, percentile95, utc, write_json

BASE=['schema_version','fixture','run_id','device_id','observer_id','service']

def run(cfg, root, service, stop_event=None):
    device=cfg.get('device_id','auto')
    if device=='auto': device=socket.gethostname()
    directory=Path(root)/cfg['run_id']/device
    directory.mkdir(parents=True,exist_ok=True)
    manifest=directory/(service+'_manifest.json')
    if manifest.exists(): raise FileExistsError('Run/device/service already exists; choose a new run_id')
    state=dict(**local_info(),schema_version=1,fixture=cfg['fixture'],run_id=cfg['run_id'],device_id=device,
               service=service,config=cfg,status='running',complete=False)
    write_json(manifest,state)
    base=dict(schema_version=1,fixture=cfg['fixture'],run_id=cfg['run_id'],device_id=device,observer_id=device,service=service)
    aborted=False
    def stop(*_):
        nonlocal aborted
        aborted=True
    if stop_event is None:
        signal.signal(signal.SIGINT,stop);signal.signal(signal.SIGTERM,stop)
    if service=='bulk':
        raw=directory/'bulk_client.csv'
        argv=[cfg.get('iperf_binary','iperf'),'-c',cfg['receiver_host'],'-p',str(cfg['ports']['bulk']),
              '-t',str(cfg['duration_s']),'-i','1','-y','C']
        if cfg.get('bulk',{}).get('offered_mbps') is not None:
            argv += ['-b',str(cfg['bulk']['offered_mbps'])+'M']
        if cfg.get('bulk',{}).get('write_buffer_bytes') is not None:
            argv += ['-l',str(cfg['bulk']['write_buffer_bytes'])]
        with raw.open('x',encoding='utf-8') as output:
            try:
                result=subprocess.run(argv,stdout=output,stderr=subprocess.PIPE,text=True,timeout=cfg['duration_s']+30)
            except Exception as exc:
                state.update(complete=False,status='failed',error=f'{type(exc).__name__}: {exc}',finished_utc=utc(),command=argv)
                write_json(manifest,state)
                raise
        (directory/'bulk_client_stderr.txt').write_text(result.stderr,encoding='utf-8')
        rows=[]
        for row in csv.reader(raw.read_text(encoding='utf-8').splitlines()):
            if len(row)>=9:
                try:
                    start,end=map(float,row[6].split('-'))
                    rows.append(dict(**base,interval_id=len(rows),measurement_side='sender',transport='TCP',
                                destination_port=cfg['ports']['bulk'],interval_start_s=start,interval_end_s=end,
                                transferred_bytes=int(row[7]),throughput_mbps=float(row[8])/1e6))
                except (ValueError,IndexError): pass
        summary=CsvLog(directory/'bulk_summary.csv',BASE+['interval_id','measurement_side','transport',
                     'destination_port','interval_start_s','interval_end_s','transferred_bytes','throughput_mbps'])
        for row in rows: summary.add(row)
        summary.close()
        state.update(complete=result.returncode==0 and bool(rows),status='complete' if result.returncode==0 and rows else 'failed',
                     returncode=result.returncode,finished_utc=utc(),command=argv)
        write_json(manifest,state)
        if not state['complete']: raise RuntimeError('Bulk test failed; preserve stderr and raw output')
        print(json.dumps(rows[-1]),flush=True)
        return rows[-1]
    settings=cfg[service]
    interval_ns=int(settings['interval_ms']*1e6)
    payload='X'*settings['payload_bytes']
    sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
    sock.bind(('0.0.0.0',0));sock.setblocking(False)
    receiver=(socket.gethostbyname(cfg['receiver_host']),cfg['ports'][service])
    collector=(socket.gethostbyname(cfg['report_host']),cfg['ports']['rtt_report'])
    report_sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
    sequence=0;pending={};finished={};recent=collections.deque();last_ack=None;report_seq=0;new_acks=[]
    totals=dict(on_time=0,late=0,timeout=0,unresolved=0)
    sent=CsvLog(directory/(service+'_sent.csv'),BASE+['seq','send_mono_ns','payload_bytes'])
    final=CsvLog(directory/'command.csv',BASE+['seq','send_mono_ns','ack_mono_ns','payload_bytes','deadline_ms','timeout_ms','rtt_ms','outcome']) if service=='command' else None
    events=CsvLog(directory/'command_ack_events.csv',BASE+['seq','receive_mono_ns','event_type','diagnostic_detail']) if service=='command' else None
    report_log=(directory/'reports_sent.jsonl').open('x',encoding='utf-8') if service=='command' else None
    selector=selectors.DefaultSelector();selector.register(sock,selectors.EVENT_READ)
    start=time.monotonic_ns();end=start+int(cfg['duration_s']*1e9);next_send=start;next_report=start
    send_error=None
    def finish(seq,ack_ns,forced=None):
        original=pending.pop(seq)
        kind,rtt=outcome(original['send_mono_ns'],ack_ns,settings['deadline_ms'],settings['timeout_ms'])
        if forced: kind,rtt=forced,None
        row={**original,'ack_mono_ns':ack_ns if kind not in ('timeout','unresolved') else None,
             'deadline_ms':settings['deadline_ms'],'timeout_ms':settings['timeout_ms'],'rtt_ms':rtt,'outcome':kind}
        final.add(row);totals[kind]+=1;finished[seq]=kind
        return kind,rtt
    def report(now):
        nonlocal report_seq
        window_ns=int(cfg['rtt_report']['window_ms']*1e6)
        while recent and recent[0][0]<now-window_ns: recent.popleft()
        values=[v for _,v in recent]
        obj=packet(cfg['run_id'],device,'rtt_report',cfg['fixture'],observer_id=device,report_seq=report_seq,
                   report_send_mono_ns=now,window_ms=cfg['rtt_report']['window_ms'],window_ack_count=len(values),
                   window_rtt_mean_ms=sum(values)/len(values) if values else None,window_rtt_p95_ms=percentile95(values),
                   sent_total=sequence,on_time_total=totals['on_time'],late_total=totals['late'],timeout_total=totals['timeout'],
                   pending_total=len(pending),last_valid_ack_age_ms=(now-last_ack)/1e6 if last_ack else None)
        # Nonoverlapping batches permit future-window labels without reusing past ACKs.
        obj['new_acks']=list(new_acks)
        report_sock.sendto(encode(obj),collector);report_log.write(json.dumps(obj,allow_nan=False)+'\n');report_log.flush();report_seq+=1
        new_acks.clear()
    try:
        while not aborted and not (stop_event and stop_event.is_set()):
            now=time.monotonic_ns()
            if now<end and now>=next_send:
                obj=packet(cfg['run_id'],device,service,cfg['fixture'],seq=sequence,payload=payload)
                # Log sender-local application send timing, not a remote or wall clock.
                send_ns=time.monotonic_ns();sock.sendto(encode(obj),receiver)
                row={**base,'seq':sequence,'send_mono_ns':send_ns,'payload_bytes':len(payload.encode())}
                sent.add(row)
                if service=='command': pending[sequence]=row
                sequence+=1
                paced_interval=interval_ns
                if service=='sensor' and settings.get('burst'):
                    burst=settings['burst'];phase=((now-start)/1e9)%burst['period_s']
                    if phase<burst['active_s']:paced_interval=int(burst['interval_ms']*1e6)
                next_send+=paced_interval
                # Skip scheduling backlog rather than emitting a catch-up packet burst.
                if next_send<now: next_send=now+paced_interval
            if service=='command':
                for key,_ in selector.select(.001):
                    for _ in range(128):
                        try: raw,peer=sock.recvfrom(8193)
                        except BlockingIOError: break
                        received=time.monotonic_ns()
                        try:
                            ack=decode(raw,'command')
                            if peer!=receiver or ack.get('message_type')!='ack' or ack['run_id']!=cfg['run_id'] or ack['device_id']!=device or ack['fixture']!=cfg['fixture']:
                                raise ValueError('ACK source/identity mismatch')
                            seq=ack['seq']
                            if seq in pending:
                                kind,rtt=finish(seq,received)
                                if kind=='timeout':
                                    events.add({**base,'seq':seq,'receive_mono_ns':received,'event_type':'ack_after_timeout'})
                                else:
                                    recent.append((received,rtt));last_ack=received
                                    new_acks.append(dict(seq=seq,rtt_ms=rtt))
                            elif seq in finished:
                                events.add({**base,'seq':seq,'receive_mono_ns':received,'event_type':'ack_after_timeout' if finished[seq]=='timeout' else 'duplicate_ack'})
                            else:
                                events.add({**base,'seq':seq,'receive_mono_ns':received,'event_type':'unmatched_ack'})
                        except (ValueError,KeyError,TypeError,UnicodeError,json.JSONDecodeError):
                            events.add({**base,'receive_mono_ns':received,'event_type':'malformed_ack'})
                now=time.monotonic_ns()
                for seq,row in list(pending.items()):
                    if now-row['send_mono_ns']>settings['timeout_ms']*1e6:finish(seq,None)
                if now>=next_report:
                    report(now);next_report=now+int(cfg['rtt_report']['interval_ms']*1e6)
            else: time.sleep(.001)
            if now>=end and not pending: break
        if stop_event and stop_event.is_set(): aborted=True
        if aborted:
            for seq in list(pending):finish(seq,None,'unresolved')
        elif service=='command': report(time.monotonic_ns())
    except Exception as exc:
        send_error=f'{type(exc).__name__}: {exc}'
        for seq in list(pending):finish(seq,None,'unresolved')
    finally:
        selector.close();sock.close();report_sock.close();sent.close()
        if final:final.close();events.close();report_log.close()
        state.update(complete=not aborted and send_error is None and not totals['unresolved'],finished_utc=utc(),
                     actual_duration_s=(time.monotonic_ns()-start)/1e9,sent=sequence,outcomes=totals,error=send_error)
        nominal=__import__('math').ceil(cfg['duration_s']*1000/settings['interval_ms'])
        if settings.get('burst'):nominal=None
        state.update(schedule='best_effort_no_catchup',nominal_message_count=nominal,
                     shortfall_from_nominal=max(0,nominal-sequence) if nominal is not None else None)
        state['status']='complete' if state['complete'] else 'incomplete'
        write_json(manifest,state)
    print(json.dumps(dict(service=service,device=device,sent=sequence,complete=state['complete'],outcomes=totals,error=send_error)),flush=True)
    if send_error: raise RuntimeError(send_error)
    return state

def main():
    p=argparse.ArgumentParser();p.add_argument('--config',required=True);p.add_argument('--root',required=True)
    p.add_argument('--service',choices=['command','sensor','bulk'],required=True)
    a=p.parse_args();cfg=load_config(a.config);run(cfg,a.root,a.service)

if __name__=='__main__':main()
