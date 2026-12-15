# SPDX-License-Identifier: GPL-2.0-only
import json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import engine

class LinuxNetwork(unittest.TestCase):
    def test_active_ethernet(self):
        names=[(1,'lo'),(2,'eno1'),(3,'wlan0'),(4,'enxusb'),(5,'veth0')]
        with tempfile.TemporaryDirectory() as tmp,patch('engine.socket.if_nameindex',return_value=names,create=True):
            root=Path(tmp)
            for idx,name in names[1:]:
                nic=root/name
                nic.mkdir()
                if name!='veth0':(nic/'device').mkdir()
                if name=='wlan0':(nic/'wireless').mkdir()
                (nic/'type').write_text('1')
                (nic/'operstate').write_text('up')
                (nic/'carrier').write_text('0' if name=='eno1' else '1')
            self.assertEqual(engine.adapters(root),[{'id':4,'name':'enxusb'}])

    @patch('engine.socket.if_indextoname',return_value='enp1s0',create=True)
    @patch('engine.shutil.which',return_value='/usr/bin/ip')
    @patch('engine.local')
    def test_neighbor_filter(self,run,which,interface):
        data=[dict(dst='fe80::1',state=['REACHABLE'],lladdr='sample'),
              dict(dst='fe80::2',state='FAILED',lladdr='sample'),
              dict(dst='fe80::3',state='STALE',lladdr='sample',dev='other'),
              dict(dst='2001:db8::1',state='STALE',lladdr='sample'),
              dict(dst='fe80::4',state='STALE',lladdr='sample')]
        run.side_effect=[(1,''),(0,json.dumps(data))]
        self.assertEqual(engine.discover(2),['fe80::1','fe80::4'])
        self.assertEqual(run.call_args.args[0],['ip','-j','-6','neigh','show','dev','enp1s0'])

    @patch('engine.socket.if_indextoname',return_value='eth0',create=True)
    @patch('engine.shutil.which',return_value=None)
    def test_missing_ip(self,which,interface):
        self.assertRaises(engine.Stop,engine.discover,2)

    @patch('engine.socket.if_indextoname',return_value='eth0',create=True)
    @patch('engine.shutil.which',return_value='/usr/bin/ip')
    @patch('engine.local',side_effect=[FileNotFoundError(),(0,'[]')])
    def test_no_ping(self,run,which,interface):
        self.assertEqual(engine.discover(2),[])

if __name__=='__main__':unittest.main()
