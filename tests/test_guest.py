# SPDX-License-Identifier: GPL-2.0-only
"""Check configuration intent and read-only WAN diagnostics. No real packets."""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

NETWORK = Path(__file__).resolve().parents[1] / 'integration/network'
sys.path.insert(0, str(NETWORK))
from guest import plan, render


class Guest(unittest.TestCase):
    def setUp(self):
        self.args = ['radio1', '192.168.78.0/24', ['192.168.1.0/24', '2001:db8::/64'], '2001:db8:1::/64']
        self.sections = plan(*self.args)
        self.rules = [r for kind, _, r in self.sections['firewall'] if kind == 'rule']

    def test_isolated_single_bss(self):
        self.assertEqual(len(self.sections['wireless']), 1)
        bss = self.sections['wireless'][0][2]
        self.assertEqual((bss['network'], bss['disabled'], bss['isolate']), ('guest','1','1'))
        self.assertEqual((bss['encryption'], bss['ieee80211w']), ('sae','2'))
        self.assertNotIn('key', bss)
        self.assertNotIn('ssid', bss)
        self.assertNotIn('br-lan',render(self.sections['network']))
        self.assertEqual(self.sections['network'][0][2]['auto'], '0')
        self.assertEqual(self.sections['dhcp'][0][2]['interface'], 'guest')

    def test_no_guest_lan_or_router_management_grant(self):
        zone = self.sections['firewall'][0][2]
        self.assertEqual((zone['input'],zone['forward']), ('REJECT','REJECT'))
        self.assertTrue(all(r['src']=='guest' for r in self.rules))
        self.assertFalse(any(k=='forwarding' for k,_,_ in self.sections['firewall']))
        for family in ('ipv4', 'ipv6'):
            rules = [r for r in self.rules if r.get('family',family)==family]
            # An AP must separately enforce L2 isolation, outside this model.
            for destination in ('guest','lan'):
                self.assertFalse(any(r.get('dest') in (destination,'*') and r['target']=='ACCEPT' for r in rules))
            incoming = [r for r in rules if 'dest' not in r and r['target']=='ACCEPT']
            ports = {r.get('dest_port') for r in incoming if 'icmp_type' not in r}
            self.assertEqual(ports, {'53','67'} if family=='ipv4' else {'53','547'})
            for r in incoming:
                if 'icmp_type' in r:
                    self.assertEqual((family,r['proto']), ('ipv6','icmp'))
                    self.assertIn('packet-too-big',r['icmp_type'])
                    self.assertNotIn('router-advertisement',r['icmp_type'])
            wan = [r for r in rules if r.get('dest')=='wan']
            self.assertEqual([r['target'] for r in wan], ['REJECT','ACCEPT'])
            self.assertIn('10.0.0.0/8' if family=='ipv4' else '2001:db8::/64', wan[0]['dest_ip'])
            self.assertEqual(wan[1]['src_ip'], self.args[1 if family=='ipv4' else 3])

    def test_no_ipv6_prefix(self):
        sections = plan(*self.args[:3])
        self.assertEqual(sections['dhcp'][0][2]['ra'],'disabled')
        self.assertNotIn('ip6addr',sections['network'][0][2])
        self.assertTrue(all(r['family']=='ipv4' for k,_,r in sections['firewall']
                            if k=='rule' and r['target']=='ACCEPT'))

    def test_conflicts_and_input(self):
        for index, value in ((0, "radio0'\nfoo"), (1, '192.168.1.0/24'), (1, '192.168.9.1/24'),
                             (1, '100.64.1.0/24'), (2, ['192.168.0.0/16']), (2, []),
                             (2,['192.168.1.0/24']), (3, '2001:db8::/64'), (3,'fc00::/64'),
                             (3, '2001:db8:3::/56'), (3,"2001:db8:1::%a'\nmalformed/64")):
            with self.subTest(index=index,value=value), self.assertRaises(ValueError):
                args=self.args.copy()
                args[index]=value
                plan(*args)


class Wan(unittest.TestCase):
    def write(self,name,text):
        path=self.base/name
        path.parent.mkdir(exist_ok=True,parents=True)
        path.write_text(text)
        return path

    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)
        template = (NETWORK/'wan-check.sh').read_text()
        fixture = re.sub(r"/(sys|proc|etc)/", r"./\1/", template)
        fixture = fixture.replace("PATH=/usr/sbin:/usr/bin:/sbin:/bin", "PATH=./bin:/bin:/usr/bin")
        self.write('script', fixture.replace('tc qdisc','./bin/tc qdisc').replace('uname -r','./bin/uname -r').replace('ip "-','./bin/ip "-'))
        self.write('proc/device-tree/compatible', 'telstra,meteor2\0mediatek,mt6890\0')
        self.write('proc/cmdline', 'bootslot=a root=/dev/mmcblk0p28')
        self.write('sys/class/net/ccmni8/type','519')
        for dev in ('ccmni8','eth0'):
            self.write('sys/class/net/'+dev+'/carrier','1')
        commands = {
            'uname': 'echo 6.12.122-test',
            'uci': '''case "$2:$3" in
               changes:*) exit 0;;
               get:network.wan.proto) echo telstra;;
               get:network.wanb.proto) echo dhcp;;
               get:network.wanb.device) echo eth0;;
               get:*flow_offloading) echo "${OFFLOAD:-0}";;
               get:*packet_steering) echo 0;;
               *) exit 1;;
               esac''',
            'ubus': 'echo "$4"',
            'jsonfilter': '''read -r iface
                case "$iface:$3" in
                *wanb:@.proto) echo dhcp;;
                *wan:@.proto) echo telstra;;
                *:@.up) echo true;;
                *:@.pending) echo false;;
                *wanb:@.l3_device) echo eth0;;
                *wan:@.l3_device) echo ccmni8;;
                *) exit 1;;
                esac''',
            'tc': 'echo "qdisc fq_codel 0: root refcnt 2"',
            'ip': '''[ "$2 $3 $4" = "route show default" ] || exit 1
            case "$1" in -4) cat v4;; -6) cat v6;; *) exit 1;; esac''',
        }
        for name,content in commands.items():
            self.write('bin/'+name, '#!/bin/sh\n'+content+'\n').chmod(0o700)
        self.write('v4','default dev ccmni8 metric 10\ndefault via 192.0.2.1 dev eth0 metric 20')
        self.write('v6','default dev eth0 metric 5\ndefault dev ccmni8 metric 10')

    def check(self, blocked=False, offload='0'):
        shell=os.environ.get('PROFILE_SHELL','/bin/sh')
        result=subprocess.run([shell,'script'],cwd=self.base,text=True,capture_output=True,
                              env={'OFFLOAD':offload}, timeout=8)
        self.assertEqual(result.returncode, int(blocked),result)
        self.assertNotIn('192.0.2.1',result.stdout)
        return result.stdout

    def test_split_preference(self):
        self.assertEqual(self.check(),'ipv4_lower_main_metric=mobile\nipv6_lower_main_metric=wired\nreachability=untested\n')

    def test_ambiguous(self):
        for line in ('', 'default dev eth0 metric 10','default dev eth0 metric 20 linkdown',
                     'default from 2001:db8::/64 dev eth0 metric 8','default dev eth0'):
            self.write('v6','default dev ccmni8 metric 10\n'+line)
            self.assertIn('ipv6_lower_main_metric=unknown',self.check())

    def test_refusals(self):
        self.assertIn('offload',self.check(True,'1'))
        self.write('etc/config/sqm','')
        self.assertIn('sqm',self.check(True))
        self.write('proc/cmdline','bootslot=b root=/dev/mmcblk0p41')
        self.assertIn('slot',self.check(True))


if __name__ == '__main__':
    unittest.main()
