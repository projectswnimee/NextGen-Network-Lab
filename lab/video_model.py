"""Video-demand forecast with whole-run splits; unrelated to the old RTT model."""
import argparse
import json
import math
import struct
from pathlib import Path
from .common import write_json,file_hash,utc
NAMES=['rate_lag2','rate_lag1','rate_now']

class DemandModel:
    def __init__(self,path,expected_format='nextgen_video_demand_v1'):
        self.data=json.loads(Path(path).read_text())
        if self.data.get('format')!=expected_format or self.data.get('features')!=NAMES or self.data.get('fixture') is not False:raise ValueError('Wrong video model')
        if not 1<=len(self.data['trees'])<=128:raise ValueError('Invalid forest')
        for tree in self.data['trees']:
            n=len(tree['value'])
            if not 0<n<=4095 or any(len(tree[k])!=n for k in ('left','right','feature','threshold')):raise ValueError('Invalid tree')
            for i in range(n):
                if not math.isfinite(tree['value'][i]) or not math.isfinite(tree['threshold'][i]):raise ValueError('Invalid numeric model')
                if tree['left'][i]!=-1 and not (i<tree['left'][i]<n and i<tree['right'][i]<n and 0<=tree['feature'][i]<3):raise ValueError('Invalid tree structure')
    def predict(self,recent):
        if len(recent)!=3 or not all(math.isfinite(x) and x>=0 for x in recent):raise ValueError('Invalid demand features')
        xs=[struct.unpack('f',struct.pack('f',v))[0] for v in recent];values=[]
        for tree in self.data['trees']:
            i=0
            while tree['left'][i]!=-1:i=tree['left'][i] if xs[tree['feature'][i]]<=tree['threshold'][i] else tree['right'][i]
            values.append(tree['value'][i])
        return max(0,sum(values)/len(values))

def dataset(root,run_id):
    directory=Path(root)/'results/video'/run_id
    if not json.loads((directory/'run.json').read_text())['complete']:raise ValueError('Incomplete video run')
    cfg=json.loads((directory/'config.json').read_text())
    if cfg['fixture']:raise ValueError('No fixture training')
    records=[json.loads(x) for x in (directory/'receiver/reports.jsonl').read_text().splitlines()];rows=[]
    for stream in (1,2,3):
        reports=[r for r in records if r['stream_id']==stream];rates=[]
        for old,new in zip(reports,reports[1:]):
            elapsed=new['elapsed_s']-old['elapsed_s']
            if elapsed<.25 or new['report_seq']!=old['report_seq']+1:rates=[];continue
            rate=(new['estimated_wire_bytes']-old['estimated_wire_bytes'])*8e-6/elapsed
            rates.append(dict(report=new,rate=rate))
            if len(rates)<3:continue
            index=reports.index(new)
            future=next((r for r in reports[index+1:] if r['elapsed_s']>=new['elapsed_s']+1),None)
            if future is None or future['elapsed_s']-new['elapsed_s']>1.75:continue
            # Target is the actually emitted average over the next >=1-second source window.
            target=(future['estimated_wire_bytes']-new['estimated_wire_bytes'])*8e-6/(future['elapsed_s']-new['elapsed_s'])
            rows.append(dict(run_id=run_id,stream_id=stream,report_seq=new['report_seq'],source_elapsed_s=new['elapsed_s'],features=[v['rate'] for v in rates[-3:]],target_mbps=target))
    if len(rows)<30:raise ValueError('Too few real video samples')
    return rows

def train(plan_path,root,output):
    import numpy as np
    import sklearn
    from sklearn.ensemble import RandomForestRegressor
    from .train import export
    plan=json.loads(Path(plan_path).read_text());groups=plan['splits'];ids=sum(groups.values(),[])
    if set(groups)!={'train','validation','test'} or any(len(v)<2 for v in groups.values()) or len(ids)!=len(set(ids)):raise ValueError('Whole-run split required')
    rows={name:sum([dataset(root,run) for run in runs],[]) for name,runs in groups.items()}
    x=lambda s:np.asarray([r['features'] for r in rows[s]]);y=lambda s:np.asarray([r['target_mbps'] for r in rows[s]])
    candidates=[]
    for depth in (3,5):
        forest=RandomForestRegressor(n_estimators=32,max_depth=depth,min_samples_leaf=5,random_state=20261205,n_jobs=1).fit(x('train'),y('train'))
        candidates.append((float(np.mean(np.abs(forest.predict(x('validation'))-y('validation')))),depth,forest))
    _,depth,forest=min(candidates,key=lambda v:v[0]);out=Path(output);out.mkdir(parents=True,exist_ok=False)
    model=export(forest,{});model.update(format='nextgen_video_demand_v1',features=NAMES,units='Mbit/s',target='Actual next >=1-second sender-estimated wire rate, including estimated headers',created_utc=utc(),plan_sha256=file_hash(plan_path),sklearn_version=sklearn.__version__,max_depth=depth,n_estimators=32,min_samples_leaf=5,seed=20261205)
    write_json(out/'model.json',model);portable=DemandModel(out/'model.json');metrics={};predictions=[]
    for split in groups:
        predicted=np.array([portable.predict(r['features']) for r in rows[split]]);native=forest.predict(x(split))
        if not np.allclose(predicted,native,atol=1e-9):raise ValueError('Video model export parity failed')
        actual=y(split);persistence=x(split)[:,-1];baseline=float(y('train').mean())
        trend=np.maximum(0,x(split)[:,-1]+.5*(x(split)[:,-1]-x(split)[:,-2]))
        metrics[split]=dict(n=len(actual),model_mae_mbps=float(np.mean(abs(predicted-actual))),persistence_mae_mbps=float(np.mean(abs(persistence-actual))),trend_mae_mbps=float(np.mean(abs(trend-actual))),training_mean_mae_mbps=float(np.mean(abs(actual-baseline))),portable_max_abs_difference=float(np.max(abs(predicted-native))))
        predictions += [dict(**row,split=split,predicted_mbps=float(pred)) for row,pred in zip(rows[split],predicted)]
    write_json(out/'evaluation.json',dict(metrics=metrics,plan=plan,model_sha256=file_hash(out/'model.json'),portable_parity=True,limitation='Small generated-video pilot; no independent environment or policy superiority established. Adaptive source sampling differs from normal H264 video encoding.'))
    with (out/'predictions.jsonl').open('x') as f:
        for row in predictions:f.write(json.dumps(row)+'\n')
    print(json.dumps(metrics,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',required=True);p.add_argument('--root',default=str(Path(__file__).resolve().parents[1]));p.add_argument('--output',required=True);a=p.parse_args();train(a.plan,a.root,a.output)
