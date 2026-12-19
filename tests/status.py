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

    def test_carrier_pin_and_personalization(self):
        for value, lock, state in [('READY','not_requested','unknown'), ('SIM PIN','unknown','pin'),
                                   ('SIM PUK','unknown','puk'), ('NOT INSERTED','unknown','absent'),
                                   ('PH-NET PIN','network','personalization'), ('PH-NETSUB PUK','subset','personalization'),
                                   ('PH-CORP PIN','corporate','personalization'), ('PH-SP PUK','provider','personalization')]:
            self.assertEqual(self.call('+CPIN: '+value)['carrierCheck'],
                             {'state':state,'lock':lock,'epsReject':None,'mipc':None})
        for x in ['+CPIN: READY\n+CPIN: PH-NET PIN','+CPIN: PH-NET PIN 123456','### AT+COPS?\n+CPIN: READY']:
            result=self.call(x)
            self.assertIsNone(result['modem']['sim'])
            self.assertEqual(result['carrierCheck']['lock'], 'unknown')
            self.assertNotIn('123456',json.dumps(result))

    def test_carrier_registration_and_policy(self):
        base='### AT+CPIN?\n+CPIN: READY\n### AT+CEREG?\n+CEREG: '
        denied='3,3,"ABCD","DEADBEF",7,0,11'
        (self.base/'jsonfilter').write_text('#!/bin/sh\necho false\n')
        doc=self.call(base+denied)
        self.assertNotIn('DEADBEF',json.dumps(doc))
        self.assertEqual(doc['carrierCheck'],{'state':'denied','lock':'not_requested','epsReject':11,'mipc':None})
        for x in ['2,3,,,7,0,11','5,3,,,7,1,11','5,3,,,7,0,500',denied+'\n+CEREG: 3,3']:
            self.assertIsNone(self.call(base+x)['carrierCheck']['epsReject'])
        for x, state in [('0,2','searching'), ('2,0','unregistered'), ('0,1','data_down'),
                         (denied+'\n### AT+C5GREG?\n+C5GREG: 2,1','data_down')]:
            self.assertEqual(self.call(base+x)['carrierCheck']['state'],state)
        self.assertEqual(self.call(base+'0,5')['carrierCheck']['state'],'roaming_policy')
        self.assertEqual(self.call(base+'0,1')['carrierCheck']['state'],'data_down')

    def test_mipc_service(self):
        helper = self.base/'telstra-cli'
        def service(detail, rc=0, at=''):
            helper.write_text('#!/bin/sh\ntest "$*" = --show_register_detail || exit 2\n'
                              'echo "status:MIPC_NW_REGISTER_STATE_'+detail+' cell_id:CANARY"\nexit '+str(rc)+'\n')
            helper.chmod(0o700)
            doc=self.call('+CPIN: READY\n'+at)
            self.assertNotIn('CANARY',json.dumps(doc))
            return doc
        self.assertEqual(service('HOME')['carrierCheck']['state'],'attached')
        self.assertEqual(service('DENIED')['carrierCheck']['state'],'inconsistent')
        for bad, rc in [('HOME status:MIPC_NW_REGISTER_STATE_ROAMING',0),('DENIED',1),('CANARY',0)]:
            self.assertIsNone(service(bad,rc)['carrierCheck']['mipc'])
        (self.base/'jsonfilter').write_text('#!/bin/sh\necho false\n')
        for detail, expected in [('HOME_SMS_ONLY','sms_only'),('ROAMING_SMS_ONLY','sms_only'),
                                 ('ATTACHED_ECC_ONLY','emergency'),('DENIED','denied'),('ROAMING','roaming_policy')]:
            doc=service(detail)
            self.assertEqual(doc['carrierCheck']['state'],expected)
            self.assertEqual(doc['carrierCheck']['lock'],'not_requested')
            self.assertIsNone(doc['network']['registration'])
        self.assertEqual(service('DENIED',at='+CEREG: 0,1')['carrierCheck']['state'],'inconsistent')
        self.assertIsNone(service('HOME endc:0 endc:1')['ca']['endc'])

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
        self.assertEqual(self.call(args=('list',)), {'status': {}, 'inbox': {}})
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
        (self.base/'net/lan1').mkdir(parents=True)
        (self.base/'net/lan1/operstate').write_text('lowerlayerdown\n')
        (self.base/'net/ccmni2/operstate').write_text('unknown\n')
        (self.base/'net/ccmni9').mkdir(parents=True)
        (self.base/'net/ccmni9/operstate').write_text('down\n')
        (self.base/'thermal/thermal_zone2').mkdir(parents=True)
        (self.base/'thermal/thermal_zone2/type').write_text('md_5g\n')
        (self.base/'thermal/thermal_zone2/temp').write_text('41800\n')
        s = self.call('+COPS: 0,2,"22802",7\n')
        self.assertEqual(s['temps']['soc_max'], 44.5)
        self.assertEqual(s['temps']['md_rf'], 41.2)
        self.assertEqual(s['temps']['md_5g'], 41.8)
        self.assertNotIn('rf_ntc', s['temps'])
        self.assertIn({'name': 'lan0', 'up': True}, s['system']['interfaces'])
        self.assertIn({'name': 'lan1', 'up': False}, s['system']['interfaces'])
        self.assertIn({'name': 'ccmni2', 'up': True}, s['system']['interfaces'])
        self.assertNotIn('ccmni9', [i['name'] for i in s['system']['interfaces']])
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

    def test_live_t750_ecell_epbseh_endc_and_celllock(self):
        # Exact formats observed on AW1000 Ultra T750 (81107.7000.00.08.01.27):
        # - +ECELL uses rat=7 for LTE
        # - +EPBSEH returns 8-hex LTE word
        # - +ECAINFO returns 6 fields (active, bw0..bw4)
        # - telstra-cli --show_register_detail reports endc=1, nr_available=2
        (self.base/'telstra-cli').write_text(
            '#!/bin/sh\necho "status:MIPC_NW_REGISTER_STATE_HOME rat:4096 endc:1 dcnr_restricted:0 nr_available:2 vops:0 cell_id:999999"\n'
        )
        (self.base/'telstra-cli').chmod(0o700)
        at_live = (
            '+CPIN: READY\n'
            '+COPS: 0,2,"22802",7\n'
            '+CEREG: 0,1\n'
            '+C5GREG: 0,0\n'
            '+ERAT: 7,0,21,0,0\n'
            '+EPBSEH: "0000009a","00000091","080000D5","080800D5000001A000007000"\n'
            '+ECAINFO: 1,200,150,0,0,0\n'
            '+ECSQ: 19,31,-398,1,1,-41,-439,4096,32,3\n'
            '+ECSQ: 64,51,-376,1,1,-45,-422,32768,4,8\n'
            '+ECELL: 3,7,"000501D1D","A47E",228,2,235,31,19,-440,-42,,6,,1,1850,'
            '7,"00FFFFFFF","FFFF",,,238,15,13,-504,-54,,0,,,2850,'
            '7,"00FFFFFFF","FFFF",,,110,15,5,-504,-70,,2,,,50\n'
        )
        s = self.call(at_live)
        self.assertEqual(s['network']['operator'], 'Sunrise')
        self.assertEqual(s['network']['tech'], '5G NSA (4G + 5G)')
        self.assertIs(s['ca']['endc'], True)
        self.assertIs(s['ca']['lte_active'], True)
        self.assertEqual(s['ca']['nr_available'], 2)
        self.assertIs(s['ca']['dcnr_restricted'], False)
        self.assertNotIn('999999', json.dumps(s))
        self.assertEqual(s['lte']['pci'], 235)
        self.assertEqual(s['lte']['earfcn'], 1850)
        self.assertEqual(s['lte']['carriers'], 2)
        self.assertEqual(s['lte']['bandwidths'], [20, 15])
        self.assertEqual(s['lte']['total_mhz'], 35)
        self.assertEqual(s['ecell']['status'], 'cells')
        self.assertEqual(len(s['ecell']['observations']), 3)
        self.assertEqual(len(s['cells']), 2)
        self.assertEqual(s['radioTrial']['lte'], [1, 3, 5, 7, 8, 28])
        self.assertEqual(s['radioTrial']['nr'], [1, 3, 5, 7, 8, 20, 28, 38, 40, 41, 77, 78, 79])
        self.assertIn('watchdog', s)
        self.assertIs(s['watchdog']['probe_configured'], False)
        self.assertIn('ca_switch', s['ca'])
        self.assertIn('e5g_opt', s['ca'])
        self.assertIn('apn', s)
        self.assertIn('dmz', s)
        self.assertIn('schedule', s)
        self.assertIn('sms', s)

    def inbox(self, listing, name='Le Wi-Fi 5G', peek=True, used=2):
        """Status with a fake modem inbox. Return the raw bytes and helper calls."""
        (self.base/'listing').write_bytes(listing)
        fake_cell = self.base/'fake-cell'
        fake_cell.write_text('#!/bin/sh\necho "$1" >> helper-calls\ncase "$1" in\n'
                             f'  sms-count) echo \'+CPMS: "SM",{used},30,"SM",{used},30\';;\n'
                             '  sms-text) echo OK;;\n'
                             + ('  sms-peek) cat listing;;\n' if peek else '  sms-peek) exit 2;;\n') +
                             '  sms-list) cat listing;;\nesac\n')
        fake_cell.chmod(0o700)
        cron_dir = self.base/'crons'
        cron_dir.mkdir(exist_ok=True)
        (cron_dir/'root').write_text('0 4 * * * [ -d /tmp/ultrawrt-radio ] || /sbin/ifup wan # ultrawrt-schedule\n')
        (self.base/'wifi-name').write_text(name+'\n')
        (self.base/'uci').write_text('#!/bin/sh\ncase "$3" in\n'
                                     '  network.wan.apn) echo internet;;\n'
                                     '  network.wan.roaming) echo 1;;\n'
                                     '  firewall.ultrawrt_dmz.enabled) echo 1;;\n'
                                     '  firewall.ultrawrt_dmz.dest_ip) echo 192.168.1.50;;\n'
                                     '  wireless.default_radio0.disabled) echo 0;;\n'
                                     '  wireless.default_radio0.ssid) cat wifi-name;;\n'
                                     '  wireless.radio0.country) echo CH;;\n'
                                     '  *) echo 0;;\n'
                                     'esac\n')
        (self.base/'flock').write_text('#!/bin/sh\nexit 0\n')
        (self.base/'flock').chmod(0o700)
        (self.base/'helper-calls').write_text('')
        env = {'AT': '', 'PATH': str(self.base)+':/usr/bin:/bin',
               'ULTRAWRT_PLMN_DB': str(ROOT/'integration/mobile/plmn.tsv'),
               'ULTRAWRT_CELL_BIN': str(fake_cell),
               'ULTRAWRT_CRON_DIR': str(cron_dir),
               'ULTRAWRT_CLI_LOCK': str(self.base/'cli.lock')}
        out = subprocess.run(['sh', self.rpc, 'call', 'status'], cwd=self.base, timeout=5,
                             capture_output=True, env=env, check=True).stdout
        status = json.loads(out.decode('utf-8'))
        self.assertEqual(status['sms']['messages'], [])
        for op in ('sms-text', 'sms-list', 'sms-peek'):
            self.assertNotIn(op, (self.base/'helper-calls').read_text())
        private = subprocess.run(['sh', self.rpc, 'call', 'inbox'], cwd=self.base, timeout=5,
                                 capture_output=True, env=env, check=True)
        self.assertEqual(private.stderr,b'')
        status['sms'] = json.loads(private.stdout.decode('utf-8'))
        self.assertEqual(set(status['sms']), {'messages','used','total'})
        return status, (self.base/'helper-calls').read_text().split()

    HEAD = b'+CMGL: 1,"REC UNREAD","CarrierInfo",,"26/12/17,22:00:00+04"\n'

    def test_sms_dmz_schedule_and_apn_status(self):
        listing = (self.HEAD + b'Welcome "5G" \\ OK\n'
                   b'+CMGL: 2,"REC READ","+4179000",,"26/12/17,21:00:00+04"\nCode 4829\nOK\n')
        s, calls = self.inbox(listing)
        self.assertEqual(s['apn'], {'apn': 'internet', 'roaming': True})
        self.assertEqual(s['dmz'], {'target_ip': '192.168.1.50'})
        self.assertEqual(s['schedule'], {'mode': 'reconnect', 'hour': 4})
        self.assertEqual(s['wifi'], {'enabled': True, 'ssid': 'Le Wi-Fi 5G', 'country': 'CH'})
        self.assertEqual((s['sms']['used'], s['sms']['total']), (2, 30))
        first, second = s['sms']['messages']
        self.assertTrue(first['unread'])
        self.assertEqual(first['sender'], 'CarrierInfo')
        self.assertEqual(first['timestamp'], '26/12/17,22:00:00+04')
        self.assertEqual(first['text'], 'Welcome "5G" \\ OK')
        self.assertEqual(second['text'], 'Code 4829')
        # Displaying the inbox must not mark messages as read when the modem allows it.
        self.assertIn('sms-peek', calls)
        self.assertNotIn('sms-list', calls)
        old, calls = self.inbox(listing, peek=False)
        self.assertEqual(old['sms'], s['sms'])
        self.assertIn('sms-list', calls)

    def test_hostile_sms(self):
        def text(body):
            s, _ = self.inbox(self.HEAD+body+b'\nOK\n', used=1)
            self.assertEqual(len(s['sms']['messages']), 1)
            self.assertIsNone(s['network']['operator'])
            self.assertEqual(s['apn']['apn'], 'internet')
            self.assertEqual(s['wifi']['country'], 'CH')
            return s['sms']['messages'][0]['text']
        # The 200-byte limit never splits an escape or a character.
        for tail in ('"', '\\', '\u00e9', '\u20ac', '\U0001f600'):
            for size in range(196, 201):
                with self.subTest(tail=tail, size=size):
                    got = text(('a'*size+tail+'zz').encode())
                    self.assertTrue(('a'*size+tail+'zz').startswith(got))
                    self.assertLessEqual(len(got.encode()), 200)
        self.assertEqual(text('\u00e9t\u00e9 \u20ac \U0001f600'.encode()), '\u00e9t\u00e9 \u20ac \U0001f600')
        for raw, expected in ((b'caf\xe9', 'caf?'), (b'\xc0\xaf', '??'), (b'\xed\xa0\x80', '???'), (b'a\tb', 'a b')):
            self.assertEqual(text(raw), expected)
        # Message text cannot pass for a status field, a modem reply or the end of the list.
        self.assertEqual(text(b'x\nSMS_END\nuci_apn evil\nwifi_country ZZ\nMODEM\n+COPS: 0,0,"FAKE",7'),
                         'x SMS_END uci_apn evil wifi_country ZZ MODEM +COPS: 0,0,"FAKE",7')
        self.assertEqual(text(b'OK\nsee you'), 'OK see you')

    def test_noise(self):
        s = self.call('+ECAINFO: 2,0,150\n+ECSQ: 0,0,0,0,0,0,-9999,4096,0,na\n'
                      '+CPIN: 1234\n+COPS: 0,0,"<bad>",null\n+ECELL: 1,13,x\nslot B')
        self.assertNotIn('<bad>',json.dumps(s))
        self.assertIsNone(s['lte']['carriers'])
        self.assertIsNone(s['lte']['rsrp'])
        self.assertIsNone(s['modem']['sim'])


if __name__ == '__main__':
    unittest.main()
