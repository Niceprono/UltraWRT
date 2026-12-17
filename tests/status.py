# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the real rpcd script with fake commands, never contact a modem."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
RPC = ROOT/'integration/racine/usr/libexec/rpcd/telstra-cell'


class Backend(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        # Keep Linux CPU accounting deterministic, even on hosts without procfs.
        self.rpc = self.base / 'rpc'
        self.rpc.write_text(RPC.read_text().replace('/usr/libexec/telstra/wan.sh','./wan.sh')
                            .replace('/sys/class/net/', './net/').replace('/sys/class/thermal/', './thermal/')
                            .replace('/proc/stat', './cpu-stat')
                            .replace('/rom/etc/telstra-image', './image-id')
                            .replace('/tmp/bootguard.ok', './guard-ok')
                            .replace('/tmp/telstra/OK', './platform-ok'))
        (self.base / 'cpu-stat').write_text('cpu  41 1 12 90 6 3 4 2 7 0\n')
        lib=(ROOT/'integration/mobile/wan.sh').read_text().replace('/sys/class/net/', './net/')
        (self.base/'wan.sh').write_text(lib.replace('ip -4 ','./ip -4 '))
        (self.base/'net/ccmni2').mkdir(parents=True)
        (self.base/'net/ccmni2/carrier').write_text('1\n')
        for name, code in {
            'ip': 'echo "inet 192.0.2.42/32"; echo "default dev ccmni2"',
            'ifstatus': 'echo "{}"',
            'uci': 'echo 0',
            'jsonfilter': 'case "$3" in @.up) echo true;; @.uptime) echo 304;; @.proto) echo telstra;; @.pending) echo false;; @.l3_device) echo ccmni2;; *ipv4*) echo 192.0.2.42;; esac',
            'telstra-at': 'printf "%s\\n" "$AT"',
        }.items():
            path = self.base/name
            path.write_text('#!/bin/sh\n'+code+'\n')
            path.chmod(0o700)
        # Run both shell and awk from BusyBox when a static copy is supplied.
        if 'BUSYBOX' in os.environ:
            for command in ['awk', 'sh']:
                (self.base/command).symlink_to(Path(os.environ['BUSYBOX']).resolve())

    def call(self, data='', args=('call', 'status'), rc=0, plmn_db=None):
        env = {'AT': data, 'PATH': str(self.base)+':/usr/bin:/bin',
               'ULTRAWRT_PLMN_DB': str(ROOT/'integration/mobile/plmn.tsv') if plmn_db is None else plmn_db}
        out = subprocess.run(['sh', self.rpc, *args], cwd=self.base, timeout=5, capture_output=True,
                             env=env, text=True)
        self.assertEqual(out.returncode, rc, out.stderr)
        return json.loads(out.stdout) if not rc else out.stdout

    def test_boot_evidence(self):
        data = self.call()['system']
        self.assertIsNone(data['image'])
        self.assertIs(data['bootguard'], False)
        self.assertIs(data['platform'], False)
        (self.base/'image-id').write_text('612-21-uwabcdef01\n')
        (self.base/'guard-ok').touch()
        data = self.call()['system']
        self.assertEqual(data['image'], '612-21-uwabcdef01')
        self.assertIs(data['bootguard'], True)
        self.assertIs(data['platform'], False)
        (self.base/'platform-ok').touch()
        (self.base/'image-id').write_text('untrusted\n612-21-uwabcdef01\n')
        data = self.call()['system']
        self.assertIsNone(data['image'])
        self.assertIs(data['platform'], True)

    def test_acl(self):
        self.assertEqual(self.call(args=('list',)), {'status': {}})
        for method in ['set_mode','reconnect','band_steer','unknown']:
            self.assertEqual(self.call(args=('call',method),rc=1),'')
        acl = json.loads((ROOT/'integration/racine/usr/share/rpcd/acl.d/luci-app-telstra-cell.json').read_text())
        self.assertEqual(acl.pop('luci-app-telstra-cell').keys(),{'description','read'})
        self.assertFalse(acl)

    def test_radio_mask(self):
        mask = '+EPBSEH: "0000009a","00000091","8000000580000001","080800D5000001A000007000"'
        r = self.call(mask)['radioTrial']
        self.assertEqual(r['lte'], [1,3,32,33,64])
        self.assertEqual(r['nr'], [1,3,5,7,8,20,28,38,40,41,77,78,79])
        for bad in [mask+'\n'+mask,mask[:-3],mask.replace('D','X')]:
            self.assertEqual(self.call(bad)['radioTrial']['lte'], [])

    def test_stale_wan(self):
        self.assertEqual(self.call()['wan']['device'], 'ccmni2')
        (self.base/'net/ccmni2/carrier').write_text('0\n')
        data = self.call()['wan']
        self.assertIs(data['up'], False)
        self.assertIsNone(data['uptime'])

    def test_lte(self):
        s = self.call('+CPIN: READY\r\n+COPS: 0,2,"22801",7\n+CEREG: 2,5\n+ERAT: 0,0,19\n'
                      '+ECAINFO: 2,200,150\n+ECSQ: 0,0,-264,0,0,-40,-396,4096,31,3\n'
                      '+ECELL: 1,13,DEADBEEF,123,228,01,17,0,0,-396,-40,0,0,0,0,1500')
        self.assertEqual(s['lte'], dict(earfcn=1500, band='B3', pci=17, carriers=2,
                         bandwidths=[20,15], total_mhz=35, rssi=-66, rsrp=-99, rsrq=-10, sinr=7.75))
        self.assertEqual(s['network']['tech'], '4G+ (LTE-A)')
        self.assertEqual(s['network']['operator'],'Swisscom')
        self.assertEqual(s['network']['registration'],'roaming')
        self.assertNotIn('DEADBEEF', json.dumps(s))
        self.assertEqual(s['modem']['sim'],'READY')
        self.assertIs(s['wan']['up'], True)
        self.assertIsNone(s['wan']['rx_bytes'])
        self.assertEqual(s['system']['cpu_total'], 159)
        self.assertEqual(s['system']['cpu_idle'], 96)

    def test_ecell_display(self):
        # 13 fields ending in three empty values, as in the UMTS capture.
        item = '2,ABC,DE,001,01,255,0,0,-380,-40,,,'
        legacy = '+ECELL: 2,' + item + ',' + item
        nr = '+ECELL: 1,11,DEADBEEF,123,001,01,0,0,0,255,-40,0,0,0,0,640320'
        s = self.call(nr)
        self.assertEqual(s['ecell'],dict(status='cells',observations=[
            dict(rat='5G',pci=0,arfcn=640320,rsrp=None,rsrq=-10)]))
        self.assertNotIn('DEADBEEF',json.dumps(s))
        self.assertIsNone(s['nr'])
        self.assertEqual(s['cells'],[])
        for line, state in [(legacy,'umts'), (legacy[:-1],'unknown'),
                            (legacy.replace('2,ABC','13,ABC'),'unknown'),
                            ('+ECELL: 0','empty'), ('','missing'),
                            (nr+'\n'+nr,'ambiguous'), (nr.replace('640320','3279166'),'unknown')]:
            self.assertEqual(self.call(line)['ecell'],dict(status=state,observations=[]))

    def test_missing_cpu(self):
        (self.base / 'cpu-stat').unlink()
        system = self.call()['system']
        self.assertIsNone(system['cpu_total'])
        self.assertIsNone(system['cpu_idle'])

    def test_nr(self):
        for act, tech in [(11,'5G SA'),(13,'5G NSA (4G + 5G)'),(7,'4G (LTE)')]:
            s = self.call(f'+CPIN: SIM PIN\n+COPS: 0,2,"22803",{act}\n'
                          '+ECSQ: 0,0,-240,0,0,-36,-380,32768,56,78')
            self.assertEqual(s['network']['tech'],tech)
            self.assertEqual(s['nr']['band'],'n78')
            self.assertEqual(s['modem']['sim'],'SIM PIN')

    def test_missing(self):
        s = self.call()
        self.assertIsNone(s['nr'])
        self.assertIsNone(s['lte']['rsrp'])
        self.assertIsNone(s['lte']['carriers'])
        self.assertIsNone(s['network']['registration'])
        self.assertIsNone(s['modem']['sim'])

    def test_rf_ntc_lan_and_world_carriers(self):
        (self.base/'thermal/thermal_zone0').mkdir(parents=True)
        (self.base/'thermal/thermal_zone0/type').write_text('soc_max\n')
        (self.base/'thermal/thermal_zone0/temp').write_text('44500\n')
        (self.base/'thermal/thermal_zone1').mkdir(parents=True)
        (self.base/'thermal/thermal_zone1/type').write_text('rf_ntc\n')
        (self.base/'thermal/thermal_zone1/temp').write_text('41200\n')
        (self.base/'net/lan0').mkdir(parents=True)
        (self.base/'net/lan0/operstate').write_text('up\n')
        s = self.call('+COPS: 0,2,"22802",7\n')
        self.assertEqual(s['temps']['soc_max'], 44.5)
        self.assertEqual(s['temps']['md_rf'], 41.2)
        self.assertNotIn('rf_ntc', s['temps'])
        self.assertIn({'name': 'lan0', 'up': True}, s['system']['interfaces'])
        self.assertEqual(s['network']['operator'], 'Sunrise')
        for plmn, expected in [
            ('22801', 'Swisscom'), ('22803', 'Salt'),
            ('26202', 'Vodafone DE'), ('23420', 'Three'),
            ('310410', 'AT and T'), ('44010', 'NTTdocomo'),
            ('22201', 'TIM'), ('21401', 'Vodafone'),
            ('50501', 'Telstra'), ('20815', 'Free'),
        ]:
            self.assertEqual(self.call(f'+COPS: 0,2,"{plmn}",7\n')['network']['operator'], expected)
        # Fallback table still works if plmn.tsv is absent
        self.assertEqual(self.call('+COPS: 0,2,"22801",7\n', plmn_db='/nonexistent/plmn.tsv')['network']['operator'], 'Swisscom')

    def test_noise(self):
        s = self.call('+ECAINFO: 2,0,150\n+ECSQ: 0,0,0,0,0,0,-9999,4096,0,na\n'
                      '+CPIN: 1234\n+COPS: 0,0,"<bad>",null\n+ECELL: 1,13,x\nslot B')
        self.assertNotIn('<bad>',json.dumps(s))
        self.assertIsNone(s['lte']['carriers'])
        self.assertIsNone(s['lte']['rsrp'])
        self.assertIsNone(s['modem']['sim'])


if __name__ == '__main__':
    unittest.main()
