"""Explicit synthetic protocol/model fixtures; no real video performance claims."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from lab.video_wire import fragments,parse,HEADER
from lab.video_demo import smooth_budgets
from lab.video_model import DemandModel

class VideoTests(unittest.TestCase):
    def test_reordered_fragments_reconstruct_exact_fixture_bytes(self):
        payload=b'LABELLED_FIXTURE_DATA_'*1000;token=b'fixture1'
        packets=list(fragments(token,1,3,9,100,payload,10,2.5));parts={}
        for packet in reversed(packets):
            item=parse(packet,token,1);parts[item['part']]=item['payload'];self.assertLessEqual(len(packet),1200)
        self.assertEqual(b''.join(parts[n] for n in range(len(parts))),payload)
        self.assertEqual(len(parts),len(packets))
    def test_invalid_and_cross_run_packets_rejected(self):
        packet=next(fragments(b'fixture1',1,0,0,0,b'x'*2000,1,2))
        for raw,token,stream in ((packet,b'fixture2',1),(packet,b'fixture1',2),(packet[:-1],b'fixture1',1),(packet+b'x'*2000,b'fixture1',1)):
            with self.assertRaises(ValueError):parse(raw,token,stream)
    def test_smoothing_preserves_cap_and_prevents_starvation(self):
        old=[3.,3.,3.]
        for _ in range(30):
            new=smooth_budgets(old,[7.5,.75,.75]);self.assertAlmostEqual(sum(new),9,places=6)
            self.assertTrue(all(x>=.5 for x in new));self.assertTrue(all(abs(a-b)<=.250002 for a,b in zip(old,new)));old=new
    def test_video_model_cannot_load_rtt_model_or_fixture(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'fixture.json';path.write_text(json.dumps(dict(format='nextgen_rtt_forest_v1',fixture=True,features=[])))
            with self.assertRaises(ValueError):DemandModel(path)
    def test_video_export_parity(self):
        try:
            import numpy as np
            from sklearn.ensemble import RandomForestRegressor
        except ImportError:self.skipTest('Training dependencies absent')
        from lab.train import export
        rng=np.random.default_rng(3);xs=rng.uniform(1,3,(60,3));ys=xs[:,-1]+.1*(xs[:,-1]-xs[:,-2]);forest=RandomForestRegressor(n_estimators=4,max_depth=3,random_state=1).fit(xs,ys)
        data=export(forest,{});data.update(format='nextgen_video_demand_v1',features=['rate_lag2','rate_lag1','rate_now'])
        # In-memory numerical fixture only; never saved to actual model/results paths.
        model=object.__new__(DemandModel);model.data=data
        np.testing.assert_allclose([model.predict(list(row)) for row in xs],forest.predict(xs),atol=1e-9)

    def test_live_features_use_consecutive_source_reports_and_reset_on_gap(self):
        from lab.video_receiver import recent_report_rates
        rates=[];previous=None
        for seq in range(5):
            current=dict(report_seq=seq,elapsed_s=seq*.5,estimated_wire_bytes=seq*125000)
            rates=recent_report_rates(previous,current,rates);previous=current
        self.assertEqual(rates,[2.,2.,2.])
        current=dict(report_seq=6,elapsed_s=3.,estimated_wire_bytes=750000)
        self.assertEqual(recent_report_rates(previous,current,rates),[])
