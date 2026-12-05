"""Replay real accounting, classifier budgets and causal model inputs from saved evidence."""
import argparse,csv,json,math
from pathlib import Path
from .pilot import ROOT
from .common import write_json,file_hash
from .challenge_contract import consecutive_rates
from .video_model import DemandModel
from .challenge_report import rows,browser_latest

def audit(directory):
 d=Path(directory);run=json.loads((d/'run.json').read_text());cfg=json.loads((d/'config.json').read_text());active=cfg.get('active_streams',[1,2,3]);checks=[]
 if not run['complete']:raise ValueError('Attempt is excluded, not an accepted measurement: '+d.name)
 assert run['health_ok'] and run['controller']['complete'] and run['controller']['shaping_removed'];checks.append('accepted health and controller cleanup')
 assets=ROOT/'media/challenge-v1';manifest=json.loads((assets/'manifest.json').read_text());assert file_hash(assets/'manifest.json')==cfg['assets_sha256'];summary=json.loads((d/'summary.json').read_text());assert {s['stream_id'] for s in summary['streams']}==set(active)
 with (d/'receiver/packets.csv').open() as f:packets=list(csv.DictReader(f))
 with (d/'receiver/frames.csv').open() as f:frames=list(csv.DictReader(f))
 for i in active:
  src=json.loads((d/f'sender-{i}/sender.json').read_text());logs=rows(d/f'sender-{i}/frames.jsonl');sent=[r for r in logs if r['kind']=='sent'];skipped=[r for r in logs if r['kind']=='intentional_skip'];rx=next(r for r in summary['streams'] if r['stream_id']==i)
  assert src['complete'] and src['assets_sha256']==cfg['assets_sha256'];assert len(logs)==src['input_frames'] and len(sent)==src['sent_frames'] and len(skipped)==src['intentional_skips'];assert {r['input_seq'] for r in logs}==set(range(src['input_frames']));assert {r['seq'] for r in sent}==set(range(src['sent_frames']))
  assert sum(manifest['streams'][i-1]['frames'][r['index']]['variants'][3]['wire_bytes'] for r in logs)==src['nominal_wire_bytes']
  assert sum(r['packets'] for r in sent)==src['sent_packets'] and sum(r['wire_bytes'] for r in sent)==src['estimated_wire_bytes']
  for r in sent:
   variant=manifest['streams'][i-1]['frames'][r['index']]['variants'][r['quality']];assert r['wire_bytes']==variant['wire_bytes'] and r['jpeg_bytes']==variant['bytes']
  ids=[int(r['packet_seq']) for r in packets if int(r['stream_id'])==i];assert len(ids)==len(set(ids)) and set(ids)<=set(range(src['sent_packets']));assert src['sent_packets']-len(ids)==rx['missing_packets']
  completed=[r for r in frames if int(r['stream_id'])==i];seqs={int(r['seq']) for r in completed};assert len(completed)==len(seqs)==rx['complete_frames'];assert src['sent_frames']-len(seqs)==rx['missing_frames'];sent_map={r['seq']:r for r in sent}
  for r in completed:
   source=sent_map[int(r['seq'])];assert int(r['index'])==source['index'] and int(r['quality'])==source['quality'] and int(r['jpeg_bytes'])==source['jpeg_bytes']
 checks.append('input/sent/skipped frames, variants and packet counts reconciled')
 telemetry=rows(d/'controller/telemetry.jsonl');assert telemetry
 for row in telemetry:
  cap=row['capacity_mbps'];budget=row['budgets_mbps'];assert abs(sum(budget.values())-cap)<1e-5 and budget['default']==1 and min(budget.values())>=.4
  classes={c['handle']:c for c in row['classes'] if c.get('class')=='htb'};assert abs(classes['1:1']['rate']*8e-6-cap)<.0001
  for name,num in [('command',10),('sensor',20),('bulk',30),('default',40)]:
   c=classes['1:'+str(num)];assert abs(c['rate']*8e-6-budget[name])<.0001 and abs(c['ceil']*8e-6-cap)<.0001 and c['prio']==(0 if num==40 else 1)
 checks.append('actual tc parent, child floors, equal video priority and ceilings verified')
 reports=rows(d/'receiver/reports.jsonl');history=rows(d/'allocations.jsonl');replays=0;causal=0;model=None
 if cfg['policy']=='ml':
  path=ROOT/'results/challenge-model/model.json';assert file_hash(path)==cfg['model_sha256'];model=DemandModel(path,expected_format='nextgen_challenge_demand_v1')
 for row in history:
  assert abs(sum(row['requested_floors_mbps'])+1-row['capacity_mbps'])<1e-5
  for i in active:
   feature=row['forecast_features'][i-1]
   if feature is None:continue
   previous=None;rate=[];found=False
   for report in reports:
    if report['stream_id']!=i or report['collector_receive_mono_ns']>row['feature_cutoff_mono_ns']:continue
    rate=consecutive_rates(previous,report,rate);previous=report
    if len(rate)==3 and max(abs(a-b) for a,b in zip(rate,feature))<1e-9:found=True
   assert found;causal+=1
   if model:assert abs(model.predict(feature)-row['forecast_mbps'][i-1])<1e-9;replays+=1
 for a,b in zip(history,history[1:]):
  if a['capacity_mbps']==b['capacity_mbps']:assert max(abs(x-y) for x,y in zip(a['requested_floors_mbps'],b['requested_floors_mbps']))<=.300002
 checks.append('past-only consecutive source features and requested-floor constraints')
 observed=[]
 for r in browser_latest(d):
  if r.get('measurement_version')!=2:continue
  assert r['stream_id'] in active;stream=next(s for s in summary['streams'] if s['stream_id']==r['stream_id']);assert r['frames_drawn']<=stream['complete_frames'];assert r['freeze_total_ms']<=r['visible_ms']+1000;observed.append(r['stream_id'])
 result=dict(run_id=d.name,fixture=False,accepted=True,active_streams=active,checks=checks,causal_feature_vectors=causal,exact_live_model_replays=replays,browser_v2_observed_streams=sorted(set(observed)),browser_claim='Canvas draw timing with visibility/intersection checks; not physical display or glass-to-glass measurement')
 write_json(d/'audit.json',result);return result
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('directory');a=p.parse_args();print(json.dumps(audit(a.directory),indent=2))
