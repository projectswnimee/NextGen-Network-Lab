"""Train on health-accepted real runs; split runs before fitting anything."""
import argparse
import json
import math
import csv
import platform
from pathlib import Path
from .common import file_hash,write_json,utc
from .features import FEATURES,HORIZON_NS,features,target
from .ml import Predictor

def lines(path):
    return [json.loads(line) for line in Path(path).read_text(encoding='utf-8').splitlines()]

def dataset(root,run_id):
    controller=Path(root)/'results/controller'/run_id;raw=Path(root)/'results/raw'/run_id
    health=json.loads((controller/'health_validation.json').read_text())
    manifest=json.loads((controller/'controller_manifest.json').read_text())
    if not health['accepted'] or not manifest['complete'] or manifest.get('fixture',False):raise ValueError('Run health/completeness rejected: '+run_id)
    for directory in (controller,raw):
        if not json.loads((directory/'validation.json').read_text())['checks_passed']:raise ValueError('Run validation failed: '+run_id)
    config=json.loads((raw/'config.json').read_text())
    if config['fixture']:raise ValueError('Fixtures may not train the real predictor')
    reports=lines(controller/'rtt_reports.jsonl');telemetry=lines(controller/'telemetry.jsonl');rows=[]
    expected=manifest['devices']
    if len(expected)!=3 or set(expected)!={'nextgen-pi1','nextgen-pi2','nextgen-pi3'}:raise ValueError('Training requires all three actual generators')
    if any(r['fixture'] or 'new_acks' not in r for r in reports):raise ValueError('Real nonoverlapping ACK batches required')
    health_hosts=set(health['expected_hosts'])
    if len(health_hosts)!=4:raise ValueError('Health evidence required for all four boards')
    grouped={d:[r for r in reports if r['device_id']==d] for d in expected}
    if any(not rs for rs in grouped.values()):raise ValueError('Missing expected report source')
    begin=max(min(r['collector_receive_mono_ns'] for r in rs) for rs in grouped.values())
    end=min(max(r['collector_receive_mono_ns'] for r in rs) for rs in grouped.values())-HORIZON_NS
    for tick in range(((begin//HORIZON_NS)+2)*HORIZON_NS,int(end)+1,HORIZON_NS):
        for device,rs in grouped.items():
            x=features(rs,telemetry,tick);y=target(rs,tick)
            if x is not None and y is not None:
                rows.append(dict(run_id=run_id,device_id=device,decision_mono_ns=tick,features=x,target_rtt_p95_ms=y))
    if len(rows)<15:raise ValueError('Too few usable one-second windows in '+run_id)
    hashes={str(p.relative_to(root)):file_hash(p) for p in [controller/'rtt_reports.jsonl',controller/'telemetry.jsonl',controller/'health.jsonl',controller/'health_validation.json',raw/'config.json']}
    return rows,hashes

def export(forest,metadata):
    trees=[]
    for estimator in forest.estimators_:
        t=estimator.tree_
        trees.append(dict(left=t.children_left.tolist(),right=t.children_right.tolist(),feature=t.feature.tolist(),threshold=t.threshold.tolist(),value=t.value[:,0,0].tolist()))
    return dict(format='nextgen_rtt_forest_v1',fixture=False,features=FEATURES,trees=trees,**metadata)

def score(y,p):
    errors=[abs(float(a)-float(b)) for a,b in zip(y,p)]
    return dict(n=len(errors),mae_ms=sum(errors)/len(errors),rmse_ms=math.sqrt(sum(e*e for e in errors)/len(errors)))

def main():
    import numpy as np
    import sklearn
    from sklearn.ensemble import RandomForestRegressor
    p=argparse.ArgumentParser();p.add_argument('--plan',required=True);p.add_argument('--root',default=str(Path(__file__).resolve().parents[1]));p.add_argument('--output',required=True)
    a=p.parse_args();plan=json.loads(Path(a.plan).read_text());groups=plan['splits'];root=Path(a.root)
    if set(groups)!={'train','validation','test'} or any(len(runs)<2 for runs in groups.values()):raise ValueError('At least two whole runs per split required')
    all_ids=sum(groups.values(),[])
    if len(set(all_ids))!=len(all_ids):raise ValueError('Run split leakage detected')
    out=Path(a.output);out.mkdir(parents=True,exist_ok=False);rows={};hashes={}
    for split,runs in groups.items():
        rows[split]=[]
        for run_id in runs:
            records,digests=dataset(root,run_id);rows[split]+=records;hashes.update(digests)
    def matrix(split):return np.array([[r['features'][k] for k in FEATURES] for r in rows[split]])
    def labels(split):return np.array([r['target_rtt_p95_ms'] for r in rows[split]])
    X=matrix('train');y=labels('train');dummy=float(np.mean(y));candidates=[]
    for depth in (3,6):
        forest=RandomForestRegressor(n_estimators=32,max_depth=depth,min_samples_leaf=5,random_state=20261205,n_jobs=1)
        forest.fit(X,np.log1p(y));prediction=np.expm1(forest.predict(matrix('validation')))
        candidates.append((score(labels('validation'),prediction)['mae_ms'],depth,forest))
    _,depth,forest=min(candidates,key=lambda item:item[0])
    model=export(forest,dict(created_utc=utc(),target='p95 of new valid ACK RTTs reported to controller during the next one-second window',horizon_ms=1000,training_plan_sha256=file_hash(a.plan),
        sklearn_version=sklearn.__version__,numpy_version=np.__version__,python_version=platform.python_version(),selected_depth=depth,
        hyperparameters=dict(n_estimators=32,max_depth=depth,min_samples_leaf=5,random_state=20261205,target_transform='log1p/expm1'),
        feature_units={k:('Mbit/s' if k.endswith('_mbps') else 'ms' if k.endswith('_ms') else 'count/s' if k.endswith('_per_s') else 'count') for k in FEATURES},
        code_hashes={name:file_hash(Path(__file__).with_name(name)) for name in ('train.py','features.py','ml.py')}))
    write_json(out/'model.json',model);predictor=Predictor(out/'model.json');metrics={};predictions=[]
    for split in groups:
        truth=labels(split);native=np.expm1(forest.predict(matrix(split)));portable=[predictor.predict(r['features']) for r in rows[split]]
        if not np.allclose(native,portable,rtol=1e-7,atol=1e-7):raise RuntimeError('Portable model parity failed')
        metrics[split]=dict(model=score(truth,portable),persistence=score(truth,[r['features']['recent_ack_p95_ms'] for r in rows[split]]),training_mean=score(truth,[dummy]*len(truth)),runs={})
        for run in groups[split]:
            ids=[i for i,r in enumerate(rows[split]) if r['run_id']==run]
            metrics[split]['runs'][run]=score([truth[i] for i in ids],[portable[i] for i in ids])
        for row,pred in zip(rows[split],portable):predictions.append(dict(**row,split=split,predicted_rtt_ms=pred))
    write_json(out/'evaluation.json',dict(metrics=metrics,portable_parity=True,plan=plan,input_hashes=hashes,model_sha256=file_hash(out/'model.json'),
        validation_candidates=[dict(max_depth=d,mae_ms=s) for s,d,_ in candidates],training_mean_ms=dummy,
        limitations=['Experimental small testbed predictor; no industry or 5G validation.','ACK-only target excludes unacknowledged commands; timeouts are separately reported.','Split by complete runs; same-day runs are not evidence of generalisation to new sites.']))
    with (out/'predictions.jsonl').open('x') as f:
        for row in predictions:f.write(json.dumps(row)+'\n')
    with (out/'features.csv').open('x',newline='') as f:
        columns=['run_id','device_id','split','decision_mono_ns']+FEATURES+['target_rtt_p95_ms','predicted_rtt_ms']
        writer=csv.DictWriter(f,fieldnames=columns);writer.writeheader()
        for row in predictions:writer.writerow({k:row.get(k,row['features'].get(k)) for k in columns})
    print(json.dumps(dict(output=str(out),test=metrics['test'],portable_parity=True),indent=2))

if __name__=='__main__':main()
