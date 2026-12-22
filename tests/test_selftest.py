# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the report against a synthetic A. Never query the host network or modem."""
import ast
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1] / 'integration'
SCRIPT = ROOT / 'selftest/ultra-selftest'


class SelfTest(unittest.TestCase):
    def write(self, name, data):
        p = self.tree / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(data)
        return p

    def program(self, name, body):
        self.write(name, '#!/bin/sh\n' + body + '\n').chmod(0o700)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tree = Path(tmp.name)
        self.shell = ['/bin/sh']
        if 'UW_BUSYBOX' in os.environ:
            bb = Path(os.environ['UW_BUSYBOX']).resolve(strict=True)
            self.shell = [str(bb), 'ash']
            (self.tree/'bin').mkdir()
            for app in 'awk tr grep cut head sed sha256sum cat'.split():
                (self.tree/'bin'/app).symlink_to(bb)

        # No test-mode override or caller-controlled input paths in the product.
        def mount(src):
            text = re.sub(r'(?<![a-z])/(tmp|proc|sys|etc|lib/apk|usr/share|usr/libexec)(?=/)',
                          lambda m: str(self.tree)+m[0], src.read_text())
            text = text.replace('PATH=/usr', f'PATH={self.tree}/bin:/usr')
            for cmd in ('netstat','dmesg','uname','id','nslookup','ip','flock'):
                text = text.replace('$('+cmd+' ', '$('+str(self.tree/'bin'/cmd)+' ')
                text = text.replace('{ '+cmd+' ', '{ '+str(self.tree/'bin'/cmd)+' ')
            text = text.replace('timeout 3 nslookup', f'timeout 3 {self.tree}/bin/nslookup')
            return text.replace('flock -n 9', f'{self.tree}/bin/flock -n 9')

        self.script = self.write('test.sh', mount(SCRIPT))
        self.write('usr/libexec/telstra/wan.sh', mount(ROOT/'mobile/wan.sh'))
        for name in ['inbox/ultra-inbox.json', 'mobile/ultra-radio.json', 'shield/ultra-shield.json', 'slots/ultra-slots.json',
                     'racine/usr/share/rpcd/acl.d/luci-app-telstra-cell.json']:
            self.write('usr/share/rpcd/acl.d/' + Path(name).name, (ROOT/name).read_text())
        self.write('etc/openwrt_release',"DISTRIB_ID='CANARY'\nDISTRIB_RELEASE='25.12.7'\n")
        self.packages()
        self.write('proc/cmdline','bootslot=a root=/dev/mmcblk0p28\n')
        self.write('proc/device-tree/compatible','telstra,meteor2\0mediatek,mt6890\0')
        self.write('proc/sys/kernel/tainted','0\n')
        self.write('proc/526/cmdline','/usr/sbin/dropbear\0-F\0-P\0/tmp/main.pid\0-l\0br-lan\0-p\0'+'22\0-s\0-k\0-g\0')
        self.write('tmp/telstra/OK','')
        self.write('tmp/bootguard.ok','')
        self.write('tmp/telstra/cli.lock','')
        self.write('proc/621/cmdline','/bin/sh\0/usr/sbin/ultra-shield\0watch\0')
        self.write('tmp/ultrawrt-shield/worker','621\n')
        self.write('sys/class/thermal/thermal_zone0/temp','20000\n')
        self.write('sys/class/thermal/thermal_zone1/temp','41200\n')
        self.write('sys/class/net/eth0/speed','2500\n')
        for dev in ('eth0','br-lan','ccmni4'):
            self.write(f'sys/class/net/{dev}/carrier','1\n')
        for phy in (0,1):
            self.write(f'sys/class/ieee80211/phy{phy}/index', f'{phy}\n')
        self.program('usr/libexec/rpcd/ultra-slots',
                     """test "$*" = 'call status' || exit 1
echo '{"active":"A","readonly_b":true}'""")
        self.program('bin/id', 'echo 0')
        self.program('bin/uname', 'case "$1" in -m) echo aarch64;; -r) echo 6.12.122;; esac')
        self.program('bin/dmesg', 'echo "Linux boot CANARY"')
        self.program('bin/telstra-state', 'echo 4')
        self.program('bin/flock', 'test "$*" = "-n 9"')
        self.program('usr/libexec/telstra/telstra-at', '''test "$*" = 'AT+CPIN? AT+CEREG? AT+C5GREG?' || exit 1
echo 'CANARY' >&2
echo '+CPIN: READY'
echo '+CEREG: 2,1,"CANARY",7'
echo '+C5GREG: 2,0' ''')
        self.program('bin/uci', '''test "$1 $2" = '-q get' || exit 1
case "$3" in
dropbear.main.DirectInterface) echo lan;;
dropbear.main.PasswordAuth|dropbear.main.RootPasswordAuth) echo off;;
wireless.radio?.country) echo CH;;
*) exit 1;;
esac''')
        self.program('bin/iw', '''test "$*" = 'reg get' && echo 'country CH: DFS-ETSI' ''')
        self.program('bin/ifstatus', """test "$*" = wan || exit 1
echo '{"up":true,"pending":false,"proto":"telstra","l3_device":"ccmni4","ipv4-address":[{"address":"192.0.2.1"}],"other":"CANARY"}'""")
        self.program('bin/jsonfilter', '''exec python3 -c '
import json,sys
d=json.load(sys.stdin)
k=sys.argv[1]
v=d[k[2:]] if k.startswith("@.") else d["ipv4-address"][0]["address"]
print(str(v).lower() if isinstance(v,bool) else v)' "$3"''')
        self.program('bin/ip', '''case "$*" in
"-4 addr show dev ccmni4") echo 'inet 192.0.2.1/32';;
"-4 route show default") echo 'default dev ccmni4 proto static';;
*) exit 1;;
esac''')
        self.program('bin/ubus', '''test "$*" = list || exit 1
printf '%s\\n' telstra-cell ultra-radio ultra-shield ultra-slots CANARY''')
        self.program('bin/netstat', 'test "$*" = "-lntupW" && cat listeners')
        self.program('bin/nslookup', '''test "$*" = "-type=A -timeout=1 -retry=1 localhost 127.0.0.1" || exit 1
printf 'Name: localhost\\nAddress: 127.0.0.1\\n' ''')
        self.rows = """tcp 0 0 0.0.0.0:22 0.0.0.0:* LISTEN 526/dropbear
tcp 0 0 :::22 :::* LISTEN 526/dropbear
tcp 0 0 127.0.0.1:80 0.0.0.0:* LISTEN 85/uhttpd
tcp 0 0 127.0.0.1:53 0.0.0.0:* LISTEN 411/dnsmasq
udp 0 0 127.0.0.1:53 0.0.0.0:* 411/dnsmasq
"""
        self.write('listeners', self.rows)

    def packages(self, uhttpd='2026.11.05~93b05e0b-r3', ubus='2026.11.05~93b05e0b-r3'):
        self.write('lib/apk/db/installed', ''.join(
            f'C:Q1CANARY=\nP:{name}\nV:{version}\nm:CANARY\n\n' for name, version in {
                'uhttpd-CANARY':'1-r1', 'uhttpd':uhttpd, 'uhttpd-mod-ubus':ubus, 'dropbear':'2026.95-r2',
                'hostapd-common':'2025.08.26~ca266cc2-r11', 'wpad-basic-mbedtls':'2025.08.26~ca266cc2-r11',
                'dnsmasq':'2.93-r6', 'procd':'2026.03.13~58eb263d-r2',
                'odhcpd-ipv6only':'2026.12.14~f2d9ebda-r1'}.items()))

    def check(self, rc, *args):
        before = {p:p.read_bytes() for p in self.tree.rglob('*') if p.is_file() and not p.is_symlink()}
        r = subprocess.run([*self.shell, self.script, *args], cwd=self.tree, text=True, capture_output=True, timeout=8)
        self.assertEqual(r.returncode, rc, (r.stdout,r.stderr))
        self.assertEqual(r.stderr, '')
        self.assertNotRegex(r.stdout, r'CANARY|192\.0\.2\.|127\.0\.0\.|@[a-z]|[a-f0-9]{24}|[0-9]{13}')
        self.assertEqual(before,{p:p.read_bytes() for p in self.tree.rglob('*') if p.is_file() and not p.is_symlink()})
        if '--json' in args:
            doc = json.loads(r.stdout)
            self.assertEqual(doc['schema'], 'ultrawrt-selftest-v1')
            self.assertEqual(doc['exit'],rc)
            return doc['checks']
        return r.stdout

    def test_good(self):
        self.assertIn('bootguard',self.check(0))
        checks = self.check(0, '--json')
        self.assertNotIn('dns_local',checks)
        self.assertEqual(checks['peak_c']['detail'],'41')
        self.assertEqual(checks['regulatory']['detail'],'CH')
        self.assertEqual(checks['shield']['status'],'off')
        self.assertEqual(checks['eth0_mbps']['detail'],'2500')
        self.assertEqual(self.check(0, '--json', '--dns')['dns_local']['status'],'ok')

    def test_versions(self):
        checks = self.check(0,'--json')
        for name, version in [('openwrt','25.12.7'),('uhttpd','2026.11.05~93b05e0b-r3'),
                              ('uhttpd_ubus','2026.11.05~93b05e0b-r3'),('dropbear','2026.95-r2'),
                              ('hostapd','2025.08.26~ca266cc2-r11'),('wpad','2025.08.26~ca266cc2-r11'),
                              ('dnsmasq','2.93-r6'),('procd','2026.03.13~58eb263d-r2'),
                              ('odhcpd','2026.12.14~f2d9ebda-r1')]:
            self.assertEqual(checks[name],{'status':'ok','detail':version})
        for old in ('2026.08.24~373145f7-r1','2026.11.04~ffffffff-r9','2025.12.31~ffffffff-r1'):
            self.packages(uhttpd=old)
            self.assertEqual(self.check(2,'--json')['uhttpd'],{'status':'fail','detail':old})
        self.packages(ubus='2026.08.24~373145f7-r1')
        self.assertEqual(self.check(2,'--json')['uhttpd_ubus']['status'],'fail')
        self.packages(uhttpd='2027.01.02~0a1b2c3d-r1')
        self.assertEqual(self.check(0,'--json')['uhttpd']['status'],'ok')
        # An unreadable or unexpected value is never printed nor accepted.
        self.packages(uhttpd='2026.11.05"CANARY')
        self.assertEqual(self.check(1,'--json')['uhttpd'],{'status':'unknown'})
        (self.tree/'lib/apk/db/installed').unlink()
        self.assertEqual(self.check(1,'--json')['dropbear'],{'status':'unknown'})

    def test_policy_parity(self):
        # Keep all package names and thresholds synchronized with the image builder.
        policy = (ROOT/'durcir-rootfs.sh').read_text()
        table = policy.split('for name, minimum in ', 1)[1].split('.items():', 1)[0]
        minimums = ast.literal_eval(table)
        script = SCRIPT.read_text()
        checks = re.findall(r'check\("[a-z_]+","([^"]+)","([^"]+)"\)', script)
        self.assertEqual(len(checks), 8)
        self.assertEqual(dict(checks), minimums)
        desktop = (ROOT.parent/'desktop/alpha3.py').read_text()
        release = re.search(r"^OPENWRT = '([0-9.]+)'$", desktop, re.M)[1]
        for source in (policy, script):
            self.assertIn(f"DISTRIB_RELEASE='{release}'", source)

    def test_all_package_floors(self):
        path = self.tree/'lib/apk/db/installed'
        original = path.read_text()
        old = {
            'uhttpd': '2026.11.05~00000000-r3', 'uhttpd-mod-ubus': '2026.11.05-r9',
            'dropbear': '2026.95-r1', 'hostapd-common': '2025.08.26~ca266cc2-r10',
            'wpad-basic-mbedtls': '2025.08.26-r10', 'dnsmasq': '2.9-r99',
            'procd': '2026.03.13~58eb263d-r1', 'odhcpd-ipv6only': '2026.12.13-r9'}
        path.write_text(''.join(f'P:{name}\nV:{v}\n\n' for name,v in old.items()))
        checks = self.check(2,'--json')
        for key in ('uhttpd','uhttpd_ubus','dropbear','hostapd','wpad','dnsmasq','procd','odhcpd'):
            self.assertEqual(checks[key]['status'], 'fail', key)
        self.packages(uhttpd='2026.11.05~93b05e0b-r0')
        self.assertEqual(self.check(2,'--json')['uhttpd']['status'],'fail')
        path.write_text(original.replace('2.93-r6','2.100-r1').replace('93b05e0b-r3','93b05e0b-r1'))
        self.assertEqual(self.check(0,'--json')['dnsmasq']['status'],'ok')

    def test_ambiguous_or_missing_packages(self):
        path = self.tree/'lib/apk/db/installed'
        original = path.read_text()
        for data in (original+original, original.replace('P:dropbear\n','P:dropbear\nV:2026.95-r2\n'),
                     original.replace('P:dropbear\n','P:other\n')):
            path.write_text(data)
            self.assertEqual(self.check(1,'--json')['dropbear'], {'status':'unknown'})

    def test_release(self):
        good = "DISTRIB_RELEASE='25.12.7'\n"
        self.write('etc/openwrt_release', "DISTRIB_RELEASE='25.12.6'\n")
        self.assertEqual(self.check(2,'--json')['openwrt'], {'status':'fail','detail':'25.12.6'})
        for text in ('', good+good, good+'DISTRIB_RELEASE=CANARY\n', "DISTRIB_RELEASE='CANARY'\n"):
            self.write('etc/openwrt_release', text)
            self.assertEqual(self.check(1,'--json')['openwrt'], {'status':'unknown'})

    def test_sim_challenges(self):
        for reply, detail in [('PH-NET PIN','personalization_required'),('PH-SP PUK','personalization_required'),
                              ('SIM PIN','pin_required'),('SIM PUK','puk_required')]:
            self.program('usr/libexec/telstra/telstra-at', f'echo "+CPIN: {reply}"')
            self.assertEqual(self.check(1,'--json')['sim']['detail'],detail)

    def test_reject_board_slot_and_options(self):
        self.check(64,'CANARY')
        self.write('proc/cmdline','bootslot=a bootslot=b root=/dev/mmcblk0p28')
        self.assertEqual(self.check(2,'--json'),{'target':{'status':'fail'}})
        self.write('proc/cmdline','bootslot=a root=/dev/mmcblk0p28')
        self.write('proc/device-tree/compatible','telstra,meteor2\0CANARY\0')
        self.assertEqual(self.check(2,'--json'),{'target':{'status':'fail'}})

    def test_reject_storage_and_kernel(self):
        self.program('usr/libexec/rpcd/ultra-slots',"""echo '{"error":"layout"}'""")
        self.write('proc/sys/kernel/tainted','128')
        self.program('bin/dmesg','echo "WARNING: CANARY"')
        s = self.check(2,'--json')
        self.assertEqual(s['storage']['status'],'fail')
        self.assertEqual(s['taint']['status'],'fail')
        self.assertEqual(s['kernel_log']['status'],'warn')
        self.assertEqual(s['sim']['status'],'unknown')

    def test_protected_slot_and_acl(self):
        self.program('usr/libexec/rpcd/ultra-slots', """echo '{"active":"A","readonly_b":false}'""")
        self.write('usr/share/rpcd/acl.d/ultra-shield.json','{}')
        s = self.check(2,'--json')
        self.assertEqual(s['slot_b_ro']['status'],'fail')
        self.assertEqual(s['acl_rpcd']['status'],'fail')

    def test_listeners_and_password(self):
        self.write('listeners',self.rows + 'tcp 0 0 :::23 :::* LISTEN 10/telnetd\n'
                   'tcp 0 0 :::8000 :::* LISTEN 85/uhttpd\n')
        self.write('proc/526/cmdline','/usr/sbin/dropbear\0-l\0br-lan\0-p\0'+'22\0-g\0')
        s = self.check(2,'--json')
        for key in ('telnet_absent','web_local','ssh_lan_keys'):
            self.assertEqual(s[key]['status'],'fail')
        self.write('listeners',self.rows)
        self.write('proc/526/cmdline','/usr/sbin/dropbear\0-s\0-g\0-l\0eth0\0-p\0'+'22\0')
        self.assertEqual(self.check(2,'--json')['ssh_lan_keys']['status'],'fail')

    def test_active_shield_and_unplugged_optional_wan(self):
        self.write('etc/ultrawrt-shield','1|strict|CANARY||0|0\n')
        self.write('tmp/ultrawrt-shield/active','')
        rules = self.write('tmp/ultrawrt-shield/rules.conf','CANARY')
        (self.tree/'tmp/dnsmasq.main.d').mkdir()
        os.link(rules,self.tree/'tmp/dnsmasq.main.d/90-ultrawrt-shield.conf')
        self.write('sys/class/net/eth0/carrier','0')
        s = self.check(0,'--json')
        self.assertEqual(s['shield']['detail'],'active')
        self.assertEqual(s['eth0_mbps']['status'],'off')
        (self.tree/'proc/621/cmdline').unlink()
        self.assertEqual(self.check(1,'--json')['shield']['status'],'unknown')

    def test_incomplete_status(self):
        (self.tree/'tmp/bootguard.ok').unlink()
        (self.tree/'tmp/telstra/cli.lock').unlink()
        self.program('bin/ip','exit 0')
        self.program('bin/iw', 'echo "country CH: DFS"; echo "country US: DFS"')
        self.program('bin/nslookup', 'echo "Address: 127.0.0.1"')
        self.write('sys/class/net/eth0/speed','"CANARY')
        self.write('tmp/ultrawrt-shield/error','download')
        s = self.check(1,'--json','--dns')
        self.assertEqual(s['bootguard']['status'],'warn')
        self.assertEqual(s['regulatory']['detail'],'mixed')
        self.assertEqual(s['sim']['status'],'unknown')
        self.assertEqual(s['mobile_path']['status'],'warn')
        self.assertEqual(s['eth0_mbps']['status'],'unknown')
        self.assertEqual(s['dns_local']['status'],'warn')
        self.assertEqual(s['shield']['status'],'warn')


if __name__ == '__main__':
    unittest.main()
