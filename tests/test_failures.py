import tempfile
import threading
import unittest
import json
from pathlib import Path
from lab.client import run

class FailureTests(unittest.TestCase):
    def test_bulk_missing_program_records_failed_manifest(self):
        with tempfile.TemporaryDirectory() as directory:
            cfg=dict(schema_version=1,fixture=True,run_id='FIXTURE_missing_program',device_id='testpi',iperf_binary='definitely-no-such-iperf-program',receiver_host='127.0.0.1',ports=dict(bulk=5001),duration_s=1)
            with self.assertRaises(FileNotFoundError):run(cfg,directory,'bulk',threading.Event())
            state=json.loads((Path(directory)/cfg['run_id']/'testpi/bulk_manifest.json').read_text())
            self.assertFalse(state['complete']);self.assertEqual(state['status'],'failed')
    def test_interrupted_sensor_is_incomplete(self):
        with tempfile.TemporaryDirectory() as directory:
            stop=threading.Event();stop.set()
            cfg=dict(schema_version=1,fixture=True,run_id='FIXTURE_interrupted',device_id='testpi',receiver_host='127.0.0.1',report_host='127.0.0.1',ports=dict(sensor=5006,rtt_report=5010),duration_s=1,sensor=dict(interval_ms=100,payload_bytes=8))
            state=run(cfg,directory,'sensor',stop);self.assertFalse(state['complete']);self.assertEqual(state['sent'],0)

if __name__=='__main__':unittest.main()
