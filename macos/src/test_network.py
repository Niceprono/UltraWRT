import unittest
from unittest.mock import patch
import engine
class MacNetwork(unittest.TestCase):
    @patch('engine.socket.if_nametoindex',return_value=7,create=True)
    @patch('engine.local')
    def test_active_ethernet_only(self,run,index):
        run.side_effect=[(0,'Hardware Port: Wi-Fi\nDevice: en0\nEthernet Address: -\n\nHardware Port: USB 10/100/1000 LAN\nDevice: en4\nEthernet Address: -\n\nHardware Port: Ethernet\nDevice: en5\n'),(0,'ether -\nstatus: active'),(0,'ether -\nstatus: inactive')]
        self.assertEqual(engine.adapters(),[{'id':7,'name':'USB 10/100/1000 LAN · en4'}])
    @patch('engine.socket.if_indextoname',return_value='en4',create=True)
    @patch('engine.local')
    def test_filter_ndp(self,run,index):
        run.side_effect=[(0,''),(0,'fe80::1%en4 peer en4 20s R\nfe80::2%en4 this en4 permanent R\nfe80::3%en4 (incomplete) en4 4s\nfe80::4%en0 other en0 15s\n2001:db8::1 other en4 15s')]
        self.assertEqual(engine.discover(7),['fe80::1'])
    @patch('engine.socket.if_indextoname',return_value='en4',create=True)
    @patch('engine.local')
    def test_no_response(self,run,index):
        run.side_effect=[(1,''),(0,'')]
        self.assertEqual(engine.discover(7),[])
    @patch('engine.local',return_value=(1,''))
    def test_permission_error(self,run):
        self.assertRaises(engine.Stop,engine.adapters)
if __name__=='__main__':unittest.main()
