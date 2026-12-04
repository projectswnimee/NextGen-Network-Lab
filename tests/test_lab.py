import copy
import json
import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path
from lab import client, receiver, summarize
from lab.common import decode,encode,outcome,packet,percentile95
from lab.controller import Policy
from lab.shaper import plan

def ports():
    sockets=[];result={}
    try:
        for name in ('command','sensor','rtt_report'):
            sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);sock.bind(('127.0.0.1',0));sockets.append(sock);result[name]=sock.getsockname()[1]
    finally:
        for sock in sockets:sock.close()
    return result

class ContractTests(unittest.TestCase):
    def test_controller_staleness_and_hold(self):
        policy=Policy();now=10_000_000_000
        high=dict(collector_receive_mono_ns=now,window_rtt_p95_ms=180,last_valid_ack_age_ms=0)
        self.assertEqual(policy.decide([high],now)['mode'],'priority')
        low=dict(high,window_rtt_p95_ms=1,collector_receive_mono_ns=now+100_000_000)
        self.assertEqual(policy.decide([low],now+100_000_000)['mode'],'priority')
        result=policy.decide([low],now+3_000_000_000)
        self.assertEqual(result['mode'],'fixed');self.assertEqual(result['reason'],'stale_or_missing_report')
        self.assertFalse(result['applied']);self.assertAlmostEqual(sum(result['budgets_mbps'].values()),10)
    def test_shaper_scope(self):
        self.assertTrue(any('5001' in command for command in plan('ngv0',dict(command=2,sensor=2,bulk=5.9,default=.1))))
        with self.assertRaises(ValueError):plan('eth0;reboot',dict(command=2,sensor=2,bulk=5.9,default=.1))
        with self.assertRaises(ValueError):plan('eth0',dict(command=10,sensor=10,bulk=10,default=.1))
    def test_boundaries(self):
        self.assertEqual(outcome(0,200_000_000,200,1000),('on_time',200))
        self.assertEqual(outcome(0,201_000_000,200,1000),('late',201))
        self.assertEqual(outcome(0,1_001_000_000,200,1000),('timeout',None))
        self.assertEqual(outcome(0,None,200,1000),('timeout',None))
        self.assertEqual(percentile95([1,2,3,4]),4)
    def test_packet_validation(self):
        for run,seq in (('../escape',0),('ok',-1),('ok',True)):
            with self.assertRaises(ValueError):decode(encode(packet(run,'pi','command',False,seq=seq)))
        with self.assertRaises(ValueError):decode(encode(packet('unlabelled','pi','sensor',True,seq=0)))
    def test_saved_fixture_answers(self):
        fixture=json.loads((Path(__file__).resolve().parents[1]/'results/fixtures/command-cases.json').read_text())
        self.assertTrue(fixture['fixture'])
        for row in fixture['cases']:
            self.assertEqual(outcome(row['send_mono_ns'],row['ack_mono_ns'],fixture['deadline_ms'],fixture['timeout_ms']),
                             (row['expected_outcome'],row['expected_rtt_ms']))
    def test_duplicate_and_post_timeout_ack(self):
        with tempfile.TemporaryDirectory() as temp:
            ps=ports();root=Path(temp);stop=threading.Event();sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
            sock.bind(('127.0.0.1',ps['command']));sock.settimeout(.01)
            def echo():
                delayed=[]
                while not stop.is_set():
                    try:
                        raw,peer=sock.recvfrom(8192);obj=decode(raw);ack=encode(dict(obj,message_type='ack'))
                        if obj['seq']==1:delayed.append((time.monotonic()+.15,peer,ack))
                        elif obj['seq']!=2:
                            sock.sendto(ack,peer)
                            if obj['seq']==0:sock.sendto(ack,peer)
                    except socket.timeout:pass
                    for due,peer,raw in list(delayed):
                        if time.monotonic()>=due:sock.sendto(raw,peer);delayed.remove((due,peer,raw))
            thread=threading.Thread(target=echo);thread.start()
            try:
                cfg=dict(schema_version=1,fixture=True,run_id='FIXTURE_duplicates',device_id='testpi',receiver_host='127.0.0.1',report_host='127.0.0.1',ports=ps,duration_s=.35,
                    command=dict(interval_ms=40,payload_bytes=8,deadline_ms=20,timeout_ms=80),rtt_report=dict(interval_ms=20,window_ms=200))
                state=client.run(cfg,root,'command',threading.Event())
                events=summarize.rows(root/cfg['run_id']/'testpi/command_ack_events.csv')
                self.assertEqual(state['outcomes']['timeout'],2)
                kinds={r['event_type'] for r in events}
                self.assertIn('duplicate_ack',kinds);self.assertIn('ack_after_timeout',kinds)
                final=summarize.rows(root/cfg['run_id']/'testpi/command.csv')
                self.assertEqual(len(final),state['sent']);self.assertEqual(len({r['seq'] for r in final}),len(final))
            finally:stop.set();thread.join(2);sock.close()
    def test_fixture_round_trip_and_accounting(self):
        for delay,drop in ((0,0),(50,3)):
            with self.subTest(delay=delay,drop=drop),tempfile.TemporaryDirectory() as temp:
                root=Path(temp);ready=root/'ready.json';stop=threading.Event();ps=ports();errors=[]
                def serve():
                    try:receiver.serve('127.0.0.1',ps,root/'receiver',ready=ready,stop_event=stop,fixture_delay_ms=delay,fixture_drop_every=drop)
                    except Exception as exc:errors.append(exc)
                thread=threading.Thread(target=serve);thread.start()
                try:
                    end=time.monotonic()+3
                    while not ready.exists() and time.monotonic()<end:time.sleep(.01)
                    self.assertTrue(ready.exists())
                    cfg=dict(schema_version=1,fixture=True,run_id='FIXTURE_contract',device_id='testpi',receiver_host='127.0.0.1',report_host='127.0.0.1',ports=ps,duration_s=.35,
                        command=dict(interval_ms=30,payload_bytes=32,deadline_ms=20,timeout_ms=150),sensor=dict(interval_ms=30,payload_bytes=32),rtt_report=dict(interval_ms=30,window_ms=200))
                    state=client.run(cfg,root/'senders','command',threading.Event())
                    client.run(cfg,root/'senders','sensor',threading.Event());time.sleep(.1)
                    result=summarize.summarize(root/'senders',root/'receiver',cfg['run_id'])
                    self.assertTrue(result['checks_passed'],result)
                    self.assertEqual(result['devices']['testpi/sensor']['missing'],0)
                    if drop:self.assertGreater(state['outcomes']['timeout'],0);self.assertGreater(state['outcomes']['late'],0)
                    else:self.assertEqual(state['outcomes']['timeout'],0)
                finally:stop.set();thread.join(3)
                self.assertFalse(thread.is_alive());self.assertEqual(errors,[])

if __name__=='__main__':unittest.main()
