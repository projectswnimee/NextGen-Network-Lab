"""Dashboard fixtures test guarded requests without SSH or hardware traffic."""
import threading
import time
import unittest
from unittest.mock import patch
from lab.dashboard import HOSTS,RunControl,authorized_request

def ready_rows():
    return [dict(host=h,device_id=d,reachable=True,current_flags=0,throttled='throttled=0x0') for d,h in HOSTS.items()]

class DashboardTests(unittest.TestCase):
    def setUp(self):
        guard=patch("lab.dashboard.HardwareLease.busy",return_value=False);guard.start();self.addCleanup(guard.stop)
    def test_local_origin_and_token_required(self):
        self.assertTrue(authorized_request('127.0.0.1:8765','http://127.0.0.1:8765','fixture','fixture',8765,True))
        for host,origin,token in [('other.test:8765','http://other.test:8765','fixture'),('127.0.0.1:8765','http://evil.test','fixture'),('127.0.0.1:8765','http://127.0.0.1:8765','wrong')]:
            self.assertFalse(authorized_request(host,origin,token,'fixture',8765,True))
    def test_ssh_identity_staleness_and_power_are_separate(self):
        app=RunControl('fixture','fixture',None,password='fixture-only');rows=ready_rows();app.update_nodes(rows);self.assertTrue(app.status()['ready'])
        rows[0]['device_id']='unexpected';app.update_nodes(rows);self.assertFalse(app.status()['ready']);self.assertFalse(app.status()['nodes'][0]['connected'])
        rows=ready_rows();rows[0]['current_flags']=5;app.update_nodes(rows);self.assertFalse(app.status()['ready']);self.assertTrue(app.status()['nodes'][0]['connected'])
        app.update_nodes(ready_rows());app.checked=time.monotonic()-21;self.assertFalse(app.status()['ready'])
    def test_bounded_settings_and_only_one_run(self):
        finished=threading.Event();entered=threading.Event();captured=[]
        def runner(args,password):
            captured.append(args);entered.set();finished.wait(3);return dict(traffic_ok=True,controller_ok=True,health_ok=True)
        app=RunControl('fixture-key','fixture-iperf',None,password='fixture-only',runner=runner);app.update_nodes(ready_rows())
        for request in [dict(profile='../escape',policy='fixed',duration_s=10),dict(profile='light',policy='fixed',duration_s=True),dict(profile='light',policy='fixed',duration_s=601)]:
            with self.assertRaises(ValueError):app.start(request)
        request=dict(profile='light',policy='fixed',duration_s=10)
        try:
            app.start(request);self.assertTrue(entered.wait(2))
            with self.assertRaises(ValueError):app.start(request)
            self.assertIn('--duration',captured[0]);self.assertEqual(captured[0][captured[0].index('--duration')+1],'10')
        finally:finished.set()
    def test_read_only_mode_cannot_start(self):
        app=RunControl('fixture','fixture',None);app.update_nodes(ready_rows())
        with self.assertRaises(ValueError):app.start(dict(profile='light',policy='fixed',duration_s=10))
