"""Fresh nominal-demand model: disjoint runs and unfamiliar held-out workloads."""
import argparse,json
from pathlib import Path
from .common import write_json,file_hash,utc
from .video_model import DemandModel,NAMES
from .challenge_contract import consecutive_rates

def dataset(directory):
 d=Path(directory)
 if not json.loads((d/'run.json').read_text())['complete'] or json.loads((d/'config.json').read_text())['fixture']:raise ValueError('Real accepted runs required')
 reports=[json.loads(x) for x in (d/'receiver/reports.jsonl').read_text().splitlines()];out=[]
 for stream in (1,2,3):
  rs=[r for r in reports if r['stream_id']==stream];previous=None;rates=[]
  for k,r in enumerate(rs):
   rates=consecutive_rates(previous,r,rates);previous=r
   if len(rates)!=3:continue
   future=next((f for f in rs[k+1:] if f['elapsed_s']>=r['elapsed_s']+1),None)
   if future is None or future['elapsed_s']-r['elapsed_s']>1.75:continue
   target=(future['nominal_wire_bytes']-r['nominal_wire_bytes'])*8e-6/(future['elapsed_s']-r['elapsed_s'])
   out.append(dict(run_id=d.name,stream_id=stream,source_elapsed_s=r['elapsed_s'],features=list(rates),target_mbps=target))
 if len(out)<30:raise ValueError('Too few observed demand reports')
 return out

def train(plan_path,root,output):
 import numpy as np,sklearn
 from sklearn.ensemble import RandomForestRegressor
 from .train import export
 plan=json.loads(Path(plan_path).read_text());groups=plan['splits'];ids=sum(groups.values(),[])
 if set(groups)!={'train','validation','test'} or any(len(x)<2 for x in groups.values()) or len(set(ids))!=len(ids):raise ValueError('Disjoint whole-run splits required')
 rows={key:sum([dataset(Path(root)/'results/challenge'/run) for run in runs],[]) for key,runs in groups.items()};x=lambda key:np.array([r['features'] for r in rows[key]]);y=lambda key:np.array([r['target_mbps'] for r in rows[key]])
 options=[]
 for depth in (3,5):
  model=RandomForestRegressor(n_estimators=48,max_depth=depth,min_samples_leaf=8,random_state=20261205,n_jobs=1).fit(x('train'),y('train'));options.append((float(np.mean(abs(model.predict(x('validation'))-y('validation')))),depth,model))
 _,depth,model=min(options,key=lambda r:r[0]);out=Path(output);out.mkdir(parents=True,exist_ok=False);data=export(model,{});data.update(format='nextgen_challenge_demand_v1',features=NAMES,units='Mbit/s',target='Next >=1-second source nominal-wire-demand counter rate, before intentional quality/frame adaptation',created_utc=utc(),plan_sha256=file_hash(plan_path),sklearn_version=sklearn.__version__,max_depth=depth,n_estimators=48,min_samples_leaf=8,seed=20261205);write_json(out/'model.json',data);portable=DemandModel(out/'model.json',expected_format='nextgen_challenge_demand_v1');metrics={};predictions=[]
 for split in groups:
  prediction=np.array([portable.predict(r['features']) for r in rows[split]]);native=model.predict(x(split));np.testing.assert_allclose(prediction,native,atol=1e-9);actual=y(split);persist=x(split)[:,-1];trend=np.maximum(0,persist+.5*(persist-x(split)[:,-2]));mean=float(y('train').mean())
  metrics[split]=dict(n=len(actual),model_mae_mbps=float(np.mean(abs(prediction-actual))),persistence_mae_mbps=float(np.mean(abs(persist-actual))),trend_mae_mbps=float(np.mean(abs(trend-actual))),training_mean_mae_mbps=float(np.mean(abs(mean-actual))),portable_max_abs_difference=float(max(abs(prediction-native))))
  predictions.extend(dict(**row,split=split,predicted_mbps=float(p)) for row,p in zip(rows[split],prediction))
 write_json(out/'evaluation.json',dict(metrics=metrics,plan=plan,model_sha256=file_hash(out/'model.json'),portable_parity=True,limitation='Generated-video, single-site pilot; unfamiliar step/random workloads held out. Predictor forecasts application demand, not network capacity. No policy superiority implied.'))
 with (out/'predictions.jsonl').open('x') as f:
  for r in predictions:f.write(json.dumps(r)+'\n')
 print(json.dumps(metrics,indent=2));return metrics
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--plan',required=True);p.add_argument('--root',required=True);p.add_argument('--output',required=True);a=p.parse_args();train(a.plan,a.root,a.output)
