import unittest
import tempfile
import json
from pathlib import Path
from unittest.mock import patch
from lab import network,shaper

class NetworkTests(unittest.TestCase):
    def test_reapply_after_restored_mq_handle(self):
        with tempfile.TemporaryDirectory() as directory,patch.object(shaper,'guard'),patch.object(shaper.subprocess,'check_output',return_value='[{"kind":"mq","handle":"8001:","root":true}]'),patch.object(shaper.subprocess,'run') as run:
            path=Path(directory)/'state.json'
            shaper.apply('eth0',dict(command=2,sensor=2,bulk=5.9,default=.1),path,allow_router=True)
            self.assertEqual(json.loads(path.read_text())['previous_root'],'mq')
            self.assertEqual(run.call_args_list[0].args[0][2],'replace')
    def test_existing_shaping_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as directory,patch.object(shaper,'guard'),patch.object(shaper.subprocess,'check_output',return_value='[{"kind":"htb","handle":"1:","root":true}]'),patch.object(shaper.subprocess,'run') as run:
            with self.assertRaises(RuntimeError):shaper.apply('eth0',dict(command=2,sensor=2,bulk=5.9,default=.1),Path(directory)/'state.json',allow_router=True)
            run.assert_not_called()
    def test_interface_without_ipv4_is_present(self):
        values=[dict(ifname='eth0',addr_info=[]),dict(ifname='wlan0',addr_info=[dict(family='inet',local='192.168.1.66',prefixlen=24),dict(family='inet6',local='fe80::1',prefixlen=64)])]
        with patch.object(network,'addresses',return_value=values):network.preflight()
    def test_subnet_overlap_rejected(self):
        values=[dict(ifname='eth0',addr_info=[]),dict(ifname='wlan0',addr_info=[dict(family='inet',local='10.77.10.50',prefixlen=24)])]
        with patch.object(network,'addresses',return_value=values):
            with self.assertRaises(ValueError):network.preflight()
    def test_router_guard_needs_verified_interface(self):
        with patch.object(shaper.os,'geteuid',return_value=0,create=True),patch.object(shaper.socket,'gethostname',return_value='nextgen-pi3'):
            with self.assertRaises(ValueError):shaper.guard('eth0',allow_router=True)
        with patch.object(shaper.os,'geteuid',return_value=0,create=True),patch.object(shaper.socket,'gethostname',return_value='nextgen-pi4'),patch.object(shaper.subprocess,'check_output',return_value='[{"addr_info":[{"local":"192.168.1.66","prefixlen":24}]}]'):
            with self.assertRaises(ValueError):shaper.guard('eth0',allow_router=True)
if __name__=='__main__':unittest.main()
