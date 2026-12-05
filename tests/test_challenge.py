"""Labelled local fixtures, never claimed as hardware performance measurements."""
import json,tempfile,unittest,math
from pathlib import Path
from unittest.mock import patch
from lab.challenge_contract import capacity,shares,smooth,demand_fps,consecutive_rates,validate,faults
from lab.challenge_wire import fragments,parse,message,unpack,CONTROL,wire_size
from lab.challenge_sender import select_quality
from lab.challenge_receiver import ChallengeReceiver
from lab import shaper

class ChallengeTests(unittest.TestCase):
 def test_capacity_schedules_and_bounded_inputs(self):
  self.assertEqual([capacity('capacity_drop',t,30) for t in (0,8,22)],[10,4.5,10])
  for args in [(True,'steady','waves','fixed',1),(61,'steady','waves','fixed',1),(30,'arbitrary','waves','fixed',1)]:
   with self.assertRaises(ValueError):validate(*args)
  self.assertTrue(faults('recovery',10,30,2)['source_pause']);self.assertFalse(faults('recovery',10,30,1)['source_pause'])
 def test_capacity_drop_overrides_smoothing_and_keeps_management_floor(self):
  old=[3,3,3]
  for cap in (4.5,4.5,3.5,10,10):
   target=shares([.1,1,8],cap);new=smooth(old,target,cap);self.assertAlmostEqual(sum(new)+1,cap,places=6);self.assertGreaterEqual(min(new),.4)
   if abs(sum(old)-(cap-1))<1e-5:self.assertLessEqual(max(abs(a-b) for a,b in zip(old,new)),.300002)
   old=new
  target=shares([1,1,0],3.5);self.assertEqual(smooth([3,3,3],target,3.5),target)
 def test_wire_variant_identity_and_reordered_fragments(self):
  raw=b'FIXTURE_JPEG_BYTES'*1800;packets=list(fragments(b'fixture2',2,1,4,17,0,raw,33,2));parts={}
  for packet in reversed(packets):
   r=parse(packet,b'fixture2',2);parts[r['part']]=r['payload'];self.assertEqual(r['quality'],1)
  self.assertEqual(b''.join(parts[k] for k in range(len(parts))),raw);self.assertEqual(wire_size(len(raw)),sum(len(p)+66 for p in packets))
  with self.assertRaises(ValueError):parse(packets[0],b'wrongrun',2)
  with self.assertRaises(ValueError):parse(packets[0][:-1],b'fixture2',2)
 def test_controls_have_bounded_identity_and_json(self):
  raw=message(CONTROL,b'fixture2',1,dict(seq=0,budget_mbps=1));self.assertEqual(unpack(raw,CONTROL,b'fixture2',1)['seq'],0)
  with self.assertRaises(ValueError):unpack(raw,CONTROL,b'fixture2',2)
  with self.assertRaises(ValueError):message(CONTROL,b'fixture2',1,dict(value=float('nan')))
 def test_quality_reduces_bytes_before_dropping_cadence(self):
  self.assertEqual(select_quality([2000,5000,10000,20000],1,10),2)
  self.assertEqual(select_quality([2000,5000,10000,20000],.2,12),0)
 def test_demand_reproducible_and_unknown_bursts_are_not_model_features(self):
  for kind in ('waves','bursts','steps','surprise'):
   values=[demand_fps(kind,t/10,2,17) for t in range(300)];self.assertTrue(all(3<=x<=12 for x in values));self.assertEqual(values,[demand_fps(kind,t/10,2,17) for t in range(300)])
 def test_consecutive_report_rate_resets_missing_reports(self):
  a=dict(elapsed_s=0,report_seq=0,nominal_wire_bytes=0);b=dict(elapsed_s=.5,report_seq=1,nominal_wire_bytes=125000);self.assertEqual(consecutive_rates(a,b,[]),[2])
  b['report_seq']=2;self.assertEqual(consecutive_rates(a,b,[2]),[])
 def test_dynamic_shaper_changes_parent_and_preserves_equal_priorities(self):
  state=dict(cap=10)
  with patch.object(shaper,'guard'),patch.object(shaper,'owned',return_value=state),patch.object(shaper.subprocess,'run') as run,patch.object(shaper,'write_json'):
   shaper.update('eth0',dict(command=1,sensor=1,bulk=1.5,default=1),'fixture',allow_router=True,cap=4.5,equal_video_priority=True)
   cmds=[c.args[0] for c in run.call_args_list];self.assertIn('1:1',cmds[-1]);self.assertTrue(all(c[-1]=='1' for c in cmds[:3]));self.assertTrue(all('4.5mbit' in c for c in cmds))
 def test_browser_counter_validation_and_monotonic_samples(self):
  with tempfile.TemporaryDirectory() as t:
   obj=object.__new__(ChallengeReceiver);obj.run_id='FIXTURE';obj.directory=Path(t);obj.lock=__import__('threading').RLock();obj.browser={};obj.streams={1:{}}
   row=dict(measurement_version=2,run_id='FIXTURE',client_id='fixture-client',stream_id=1,sample_seq=0,frames_drawn=2,visible_ms=1000,hidden_ms=0,freeze_events=0,freeze_total_ms=0,longest_freeze_ms=0,startup_ms=20)
   obj.browser_report(row);obj.browser_report(row);self.assertEqual(len((Path(t)/'browser.jsonl').read_text().splitlines()),1)
   bad=dict(row,sample_seq=1,frames_drawn=1)
   with self.assertRaises(ValueError):obj.browser_report(bad)
   with self.assertRaises(ValueError):obj.browser_report(dict(row,run_id='OTHER'))
   with self.assertRaises(ValueError):obj.browser_report(dict(row,freeze_total_ms=10000))

 def test_exclusive_lease_releases_on_exception(self):
  from lab.experiment_lease import HardwareLease
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'fixture.lock'
   try:
    with HardwareLease(p):
     self.assertTrue(HardwareLease.busy(p))
     with self.assertRaises(RuntimeError):
      with HardwareLease(p):pass
     raise ValueError('fixture failure')
   except ValueError:pass
   self.assertFalse(HardwareLease.busy(p))

 def test_isolated_pi3_cannot_block_or_join_a_healthy_two_source_run(self):
  import threading
  from types import SimpleNamespace
  from lab.dashboard import RunControl,HOSTS
  app=RunControl('fixture-key','fixture-iperf',None,password='fixture-only');app.challenge=SimpleNamespace(status=lambda:dict(assets_available=True,challenge_model_available=True));ready=[dict(host=ip,device_id=name,reachable=True,current_flags=5 if name=='nextgen-pi3' else 0) for name,ip in HOSTS.items()];app.update_nodes(ready);done=threading.Event();captured=[]
  def runner(run,request):captured.append(request);done.set()
  app._run=runner
  request=dict(profile='challenge',policy='reactive',duration_s=30,scenario='recovery',workload='bursts',seed=1,active_streams=[1,2,3])
  with patch('lab.dashboard.HardwareLease.busy',return_value=False):
   with self.assertRaises(ValueError):app.start(request)
   app.start(dict(request,active_streams=[1,2]));self.assertTrue(done.wait(2));self.assertEqual(captured[0]['active_streams'],[1,2])

 def test_reassembled_variant_hash_and_duplicate_accounting_on_localhost(self):
  import hashlib,socket,time
  from lab.challenge_wire import HELLO
  with tempfile.TemporaryDirectory() as t:
   root=Path(t);data=b'LABELLED_FIXTURE_BYTES'*160;variant=dict(sha256=hashlib.sha256(data).hexdigest(),psnr_vs_source_db=None);(root/'manifest.json').write_text(json.dumps(dict(streams=[dict(title='Fixture only',frames=[dict(variants=[variant]*4)])])))
   sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);sock.bind(('127.0.0.1',0));port_holder=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);port_holder.bind(('127.0.0.1',0));port=port_holder.getsockname()[1];port_holder.close()
   rx=ChallengeReceiver(root,b'fixture2',{1:'127.0.0.1'},root/'fixture-results','FIXTURE','fixed',20,bind='127.0.0.1',ports={1:port});rx.thread.start();self.assertTrue(rx.ready.wait(2));self.assertIsNone(rx.error)
   try:
    sock.sendto(message(HELLO,b'fixture2',1,dict(ready=True,device_id='nextgen-pi1')),('127.0.0.1',port));end=time.monotonic()+2
    while not rx.hello_ready() and time.monotonic()<end:time.sleep(.01)
    packets=list(fragments(b'fixture2',1,0,0,0,0,data,3,1))
    for raw in reversed(packets):sock.sendto(raw,('127.0.0.1',port))
    sock.sendto(packets[0],('127.0.0.1',port))
    bad=list(fragments(b'fixture2',1,0,1,0,len(packets),b'X'*len(data),4,1))
    for raw in bad:sock.sendto(raw,('127.0.0.1',port))
    end=time.monotonic()+2
    while rx.status()['streams'][0]['corrupt_frames']<1 and time.monotonic()<end:time.sleep(.01)
    state=rx.status()['streams'][0];self.assertEqual(state['complete_frames'],1);self.assertEqual(state['corrupt_frames'],1);self.assertEqual(state['received_packets'],len(packets)+len(bad))
   finally:rx.stop.set();rx.thread.join(2);sock.close()

 def _comparison_fixture(self,root,fail=False,cancel=False):
  import threading
  from types import SimpleNamespace
  from lab.common import write_json
  model=root/'model/model.json';model.parent.mkdir();model.write_text('LABELLED_MODEL_FIXTURE');demo=SimpleNamespace(model_path=model,lock=threading.RLock(),state={},cancel_requested=threading.Event(),calls=[],fail=fail)
  def run(run_id,duration,policy,scenario,workload,seed,active_streams):
   folder=root/'results/challenge'/run_id;folder.mkdir(parents=True,exist_ok=False);demo.calls.append(run_id);write_json(folder/'config.json',dict(fixture=True,policy=policy,scenario=scenario,workload=workload,seed=seed,duration_s=duration,active_streams=list(active_streams)))
   write_json(folder/'run.json',dict(complete=not demo.fail))
   if demo.fail:demo.fail=False;raise RuntimeError('Fixture-only power rejection')
   if cancel and len(demo.calls)==1:demo.cancel_requested.set()
  demo.run=run
  def report(plan,path):
   accepted=[x for x in plan['runs'] if (root/'results/challenge'/x['run_id']/'run.json').exists() and json.loads((root/'results/challenge'/x['run_id']/'run.json').read_text())['complete']]
   return dict(complete=len(accepted)==len(plan['runs']))
  return demo,report

 def test_comparison_resume_retains_failed_attempt_and_does_not_rerun_accepted(self):
  from lab.challenge_study import comparison
  from lab.experiment_lease import HardwareLease
  with tempfile.TemporaryDirectory() as t:
   root=Path(t);demo,report=self._comparison_fixture(root,fail=True)
   with patch('lab.challenge_study.ROOT',root),patch('lab.challenge_study.comparison_report',side_effect=report),patch('lab.experiment_lease.HardwareLease',side_effect=lambda:HardwareLease(root/'fixture.lock')):
    with self.assertRaises(RuntimeError):comparison(demo,'FIXTURE',30,seeds=(1,),active_streams=[1,2])
    original=(root/'results/challenge-comparisons/FIXTURE/plan-original.json').read_bytes();result=comparison(demo,'FIXTURE',30,seeds=(1,),active_streams=[1,2]);self.assertTrue(result['complete']);self.assertEqual(len(demo.calls),7)
    result=comparison(demo,'FIXTURE',30,seeds=(1,),active_streams=[1,2]);self.assertEqual(len(demo.calls),7);self.assertEqual(original,(root/'results/challenge-comparisons/FIXTURE/plan-original.json').read_bytes());plan=json.loads((root/'results/challenge-comparisons/FIXTURE/plan.json').read_text());self.assertEqual(plan['runs'][0]['excluded_attempts'],['FIXTURE_1']);self.assertEqual(plan['runs'][0]['run_id'],'FIXTURE_1_retry2')

 def test_stop_between_runs_is_resumable_without_losing_completed_results(self):
  from lab.challenge_study import comparison
  from lab.experiment_lease import HardwareLease
  with tempfile.TemporaryDirectory() as t:
   root=Path(t);demo,report=self._comparison_fixture(root,cancel=True)
   with patch('lab.challenge_study.ROOT',root),patch('lab.challenge_study.comparison_report',side_effect=report),patch('lab.experiment_lease.HardwareLease',side_effect=lambda:HardwareLease(root/'fixture.lock')):
    result=comparison(demo,'FIXTURE_STOP',30,seeds=(1,),active_streams=[1,2]);self.assertFalse(result['complete']);self.assertEqual(len(demo.calls),1)
    result=comparison(demo,'FIXTURE_STOP',30,seeds=(1,),active_streams=[1,2]);self.assertTrue(result['complete']);self.assertEqual(len(demo.calls),6)

 def test_existing_model_is_rejected_before_new_collection(self):
  from lab.challenge_study import collection
  from lab.experiment_lease import HardwareLease
  with tempfile.TemporaryDirectory() as t:
   root=Path(t);demo,_=self._comparison_fixture(root)
   with patch('lab.challenge_study.ROOT',root),patch('lab.experiment_lease.HardwareLease',side_effect=lambda:HardwareLease(root/'fixture.lock')):
    with self.assertRaises(ValueError):collection(demo,'FIXTURE_RECOLLECT',30,active_streams=[1,2])
    self.assertFalse(demo.calls)
