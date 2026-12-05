"""Labelled synthetic fixtures verify causality and export, never performance."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from lab.features import FEATURES,features,target
from lab.health import assess
from lab.ml import Predictor

def fixture_reports():
    return [dict(report_seq=i,collector_receive_mono_ns=i*200_000_000,
        new_acks=[dict(seq=i,rtt_ms=i+1)],last_valid_ack_age_ms=1,window_rtt_p95_ms=i+1,
        pending_total=0,sent_total=i+1,timeout_total=0) for i in range(21)]

class MLTests(unittest.TestCase):
    def test_features_are_past_only_and_labels_are_future_only(self):
        reports=fixture_reports();tick=2_000_000_000
        stats=[dict(sample_mono_ns=tick-1,class_rates_mbps={h:1 for h in ('1:10','1:20','1:30','1:40')})]
        x=features(reports,stats,tick);self.assertIsNotNone(x)
        changed=copy.deepcopy(reports)
        for r in changed:
            if r['collector_receive_mono_ns']>tick:r['new_acks'][0]['rtt_ms']=9999;r['window_rtt_p95_ms']=9999
        self.assertEqual(x,features(changed,stats,tick));self.assertNotEqual(target(reports,tick),target(changed,tick))
        self.assertEqual(x['recent_ack_p95_ms'],11);self.assertEqual(target(reports,tick),16)
    def test_stale_gaps_and_incomplete_future_are_missing(self):
        rs=fixture_reports();tick=2_000_000_000
        stats=[dict(sample_mono_ns=tick,class_rates_mbps={h:0 for h in ('1:10','1:20','1:30','1:40')})]
        self.assertIsNone(features(rs,[],tick))
        self.assertIsNone(features([r for r in rs if r['report_seq']!=8],stats,tick))
        self.assertIsNone(target(rs,4_000_000_000))
        self.assertIsNone(target([r for r in rs if r['report_seq']!=13],tick))
    def test_health_requires_all_hosts_and_preserves_history(self):
        row=dict(host='pi',reachable=True,observed_utc='fixture',flags=0x50000,current_flags=0,historical_flags=5,uptime_s=10)
        self.assertTrue(assess([row],['pi'])['accepted'])
        self.assertFalse(assess([row],['pi','missing'])['accepted'])
        self.assertFalse(assess([row,dict(row,current_flags=5)],['pi'])['accepted'])
        self.assertFalse(assess([row,dict(row,uptime_s=1)],['pi'])['accepted'])
        self.assertFalse(assess([dict(row,historical_flags=0),row],['pi'])['accepted'])
    def test_portable_fixture_and_invalid_tree_rejected(self):
        model=dict(format='nextgen_rtt_forest_v1',fixture=True,features=FEATURES,
            trees=[dict(left=[1,-1,-1],right=[2,-1,-1],feature=[0,-2,-2],threshold=[1,-2,-2],value=[0,0,1])])
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'fixture-model.json';path.write_text(json.dumps(model))
            with self.assertRaises(ValueError):Predictor(path)
            m=Predictor(path,allow_fixture=True);self.assertEqual(m.predict(dict.fromkeys(FEATURES,0)),0)
            with self.assertRaises(ValueError):m.predict(dict.fromkeys(FEATURES,float('nan')))
            model['trees'][0]['left'][0]=0;path.write_text(json.dumps(model))
            with self.assertRaises(ValueError):Predictor(path,allow_fixture=True)
    def test_sklearn_export_parity_on_fixture_only(self):
        try:
            import numpy as np
            from sklearn.ensemble import RandomForestRegressor
        except ImportError:self.skipTest('Optional training dependencies absent')
        from lab.train import export
        rng=np.random.default_rng(20);x=rng.uniform(0,10,(100,len(FEATURES)));y=np.log1p(x[:,0]*2+x[:,1])
        forest=RandomForestRegressor(n_estimators=4,max_depth=3,random_state=1).fit(x,y)
        artifact=export(forest,{});artifact['fixture']=True
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'fixture.json';path.write_text(json.dumps(artifact));predictor=Predictor(path,allow_fixture=True)
            portable=[predictor.predict(dict(zip(FEATURES,row))) for row in x]
            np.testing.assert_allclose(portable,np.expm1(forest.predict(x)),rtol=1e-7,atol=1e-7)

if __name__=='__main__':unittest.main()
