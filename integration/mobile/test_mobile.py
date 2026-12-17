# SPDX-License-Identifier: GPL-2.0-only
"""Exercise POSIX shell in an isolated directory, with only fake modem/network tools."""
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
UPSTREAM = Path(sys.argv.pop(1)).resolve() if len(sys.argv) > 1 else None
SHELL = os.getenv("ULTRA_TEST_SH", "/bin/sh")


class Sandbox(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.bin = self.root / 'bin'
        self.bin.mkdir()
        self.env = {"PATH": f"{self.bin}:/usr/bin:/bin", "LC_ALL": "C"}
        self.fake("telstra-state", "echo 4")
        self.fake("telstra-sigs", "echo protected")
        self.write("sigs", "protected\n")
        self.write("net/ccmni2/statistics/rx_packets", "5\n")

        self.write("net/ccmni2/carrier", "1\n")
        self.write("net/ccmni2/operstate", "up\n")
        self.write("uptime", "1234.0 0\n")
        self.write("OK","")
        self.fake("ifstatus", 'echo "$1"')
        self.fake("timeout", 'case "$1" in -k|-s) shift 3;; *) exit 1;; esac; exec "$@"')
        self.fake("uci", '[ "$3" = network.wan.proto ] && echo telstra; exit 0')
        self.fake("jsonfilter", """
read -r iface
case "$3" in
    '@.proto') echo "${PROTO:-telstra}";;
    '@.up') echo true;;
    '@.pending') echo "${PENDING:-false}";;
    '@.available'|'@.autostart') echo "${AUTO:-true}";;
    '@.l3_device') echo "${DEVICE:-ccmni2}";;
    '@.errors[0].code') echo "$ERROR";;
    '@["ipv4-address"][0].address') [ -n "$IPV6_ONLY" ] || echo 192.0.2.56;;
    '@["ipv6-prefix"][0].address') [ "$iface" = wan_6 ] && echo 2001:db8::;;
esac
""")
        self.fake("ip", """
case "$1:$2" in
    -4:addr) [ -n "$STALE" ] && [ -e writes ] && [ ! -e resumed ] && exit 0
          echo "inet ${ADDR:-192.0.2.56}/32";;
    -4:route) [ "$*" = "-4 route show default" ] || exit 1; echo "default dev ${ROUTE:-${DEVICE:-ccmni2}}";;
    -6:addr) [ -z "$NO_IPV6" ] && echo "inet6 2001:db8::1/64 scope global";;
    -6:route) [ "$*" = "-6 route show default" ] || exit 1; echo "default dev ${ROUTE6:-${DEVICE:-ccmni2}}";;
    *) exit 1;;
esac
""")
        self.fake("ubus", """
[ "$1 $2" = "call network.interface" ] && [ "$4" = '{"interface":"wan"}' ] || exit 1
echo "$3" >> reconnect
[ "$3" = up ] && touch resumed
""")
        lib = (HERE / 'wan.sh').read_text().replace('/sys/class/net/', './net/')
        lib = lib.replace('/tmp/telstra/', './').replace('/tmp/', './')
        lib = lib.replace('ip -4 ', './bin/ip -4 ').replace('ip -6 ', './bin/ip -6 ')
        self.write('bin/wan.sh', lib.replace('timeout -s KILL ', './bin/timeout -s KILL '))

    def write(self, name, value):
        path = self.root / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text(value)
        return path

    def fake(self, tool, body):
        self.write("bin/" + tool, "#!/bin/sh\n" + body + "\n").chmod(0o700)

    def run_sh(self, *args, code=0, **env):
        p = subprocess.run([SHELL, *args], cwd=self.root,
                           env={**self.env, **env}, capture_output=True, text=True, timeout=30,
                           preexec_fn=lambda: signal.signal(signal.SIGHUP, signal.SIG_DFL))
        self.assertEqual(p.returncode, code, p.stderr + p.stdout)
        return p.stdout.strip()


@unittest.skipUnless(UPSTREAM, 'Pass the pinned upstream path to test netifd')
class Netifd(Sandbox):
    def setUp(self):
        super().setUp()
        base = Path('openwrt612/files')
        names = [base / 'lib/netifd/proto/telstra.sh', base / 'usr/sbin/telstra-monitor']
        for name in names:
            self.write(name, (UPSTREAM / name).read_text())
        subprocess.run(['git', 'apply', HERE / 'passive-monitor.patch'], cwd=self.root, check=True)
        for path in names:
            self.run_sh('-n', path)
        source = (self.root / names[0]).read_text()
        self.write('setup', 'INCLUDE_ONLY=1\n' + source.replace('/tmp/telstra/OK', './missing') + """
json_get_vars() { apn=$APN; rat_mode=$RAT; band_mask=$MASK; probe_ipv4=$PROBE; }
tfail() { echo "$2"; }
proto_telstra_setup wan
""")
        monitor = (self.root / names[1]).read_text()
        self.write('monitor', monitor.replace('/usr/libexec/telstra/', './bin/')
                   .replace('/tmp/telstra/', './').replace('/proc/uptime', './uptime')
                   .replace('/tmp/ultrawrt-radio','./ultrawrt-radio').replace('sleep 10', './bin/sleep 10').replace('ping -c', './bin/ping -c')
                   .replace('/usr/sbin/', '').replace('/sys/class/net/', './net/')
                   .replace('/tmp/telstra/sigs', './sigs')
                   .replace('/etc/init.d/telstra-modem', 'telstra-modem'))
        self.fake('sleep', 'echo tick >> counts; [ "$(wc -l < counts)" -le 18 ]')
        self.fake('ping', 'echo "$*" >> probes; exit 1')
        self.fake('telstra-cli', 'echo "MIPC_NW_REGISTER_STATE_${NET:-HOME}"')
        self.fake('telstra-modem', 'echo "$*" > stopped')

    def test_validation(self):
        for k, v, expected in [
            ('APN', 'carrier.example', 'MODEM_DATA_NOT_READY'),
            ('APN', 'a' * 64, 'BAD_APN'), ('APN', 'carrier\nextra', 'BAD_APN'),
            ('APN', '-option', 'BAD_APN'), ('APN', 'a"b', 'BAD_APN'),
            ('RAT', '3', 'MODEM_DATA_NOT_READY'), ('RAT', '12', 'BAD_MODE'),
            ('MASK', 'AABBCCDD ' * 3, 'BAD_MASK'), ('MASK', '*', 'BAD_MASK'),
            ('MASK', 'AABBCCDD AABBCCDD ' + 'A'*16 + ' ' + 'F'*24, 'MODEM_DATA_NOT_READY'),
            ('PROBE', '192.0.2.1', 'MODEM_DATA_NOT_READY'),
            ('PROBE', '111.2.3.256', 'BAD_PROBE'), ('PROBE', '127.0.0.1', 'BAD_PROBE'),
            ('PROBE', '224.0.0.1', 'BAD_PROBE'), ('PROBE', '10.0.0.01', 'BAD_PROBE'),
            ('PROBE', '10.0.0.1\ntext', 'BAD_PROBE'), ('PROBE', 'example.org', 'BAD_PROBE')
        ]:
            with self.subTest(k=k, v=v):
                self.assertEqual(self.run_sh('setup', code=1, **{k: v}), expected)

    def test_passive_idle(self):
        self.run_sh('monitor', 'ccmni2', '0', '')
        self.assertFalse((self.root / 'probes').exists())

    def test_new_device(self):
        self.run_sh('monitor', 'ccmni1', '0', '')
        self.assertFalse((self.root / 'wan-retries').exists())

    def test_stale(self):
        (self.root / 'net/ccmni2/carrier').unlink()
        self.write('net/ccmni2/operstate','down\n')
        self.assertIn('stale mobile WAN',self.run_sh('monitor','ccmni1','0','',code=1))
        self.assertEqual(len((self.root/'counts').read_text().splitlines()),3)
        self.assertFalse((self.root / 'probes').exists())

    def test_retry_limit(self):
        for kw in [dict(ADDR='192.0.2.77'),dict(ROUTE='eth0')]:
            self.write('counts','')
            self.assertIn('stale mobile WAN',self.run_sh('monitor','ccmni2','0','',code=1,**kw))
        self.run_sh('monitor','ccmni2','0','',ROUTE='eth0')
        self.write('counts','')
        self.write('uptime','1835.00 0\n')
        self.assertIn('stale mobile WAN',self.run_sh('monitor','ccmni2','0','',code=1,ROUTE='eth0'))

    def test_refuse_ambiguous(self):
        for kw in [dict(DEVICE='ccmni1/../eth0'),dict(DEVICE='eth0'),dict(PROTO='dhcp'),
                   dict(PENDING='true'),dict(AUTO='false')]:
            self.run_sh('monitor','ccmni2','0','',ROUTE='eth0',**kw)
            self.write('counts','')
        self.assertFalse((self.root / 'wan-retries').exists())

    def test_radio_owned(self):
        (self.root/'ultrawrt-radio').mkdir()
        self.run_sh('monitor','ccmni2','0','192.0.2.2',ROUTE='eth0')
        self.assertFalse((self.root/'wan-retries').exists())
        self.assertFalse((self.root/'probes').exists())

    def test_transient(self):
        self.fake('sleep', 'echo tick >> counts; n=$(wc -l <counts); [ "$n" -gt 2 ] && echo 1 >net/ccmni2/carrier; [ "$n" -le 6 ]')
        self.write("net/ccmni2/carrier","0\n")
        self.run_sh('monitor','ccmni2','0','')
        self.assertFalse((self.root / 'wan-retries').exists())

    def test_opt_in(self):
        self.assertIn('probe failed twice', self.run_sh('monitor', 'ccmni2', '0', '192.0.2.2', code=1))
        self.assertEqual((self.root / 'probes').read_text().splitlines(),
                         ['-c 1 -W 5 -I ccmni2 192.0.2.2'] * 2)

    def test_lost_registration(self):
        self.assertIn('no network', self.run_sh('monitor', 'ccmni2', '0', '', NET='NONE', code=1))

    def test_roaming_denied(self):
        self.assertIn('roaming blocked', self.run_sh('monitor', 'ccmni2', '0', '', NET='ROAMING', code=1))

    def test_roaming_recovery_allowed(self):
        self.assertIn('stale mobile WAN', self.run_sh('monitor', 'ccmni2', '1', '', NET='ROAMING', ROUTE='eth0', code=1))

    def test_ipv6_only_snapshot(self):
        self.write('counts', '')
        self.run_sh('monitor', 'ccmni2', '0', '', IPV6_ONLY='1')
        self.assertFalse((self.root / 'wan-retries').exists())
        self.write('counts', '')
        self.assertIn('stale mobile WAN', self.run_sh('monitor', 'ccmni2', '0', '', IPV6_ONLY='1', ROUTE6='eth0', code=1))

    def test_protected(self):
        self.write("sigs", "changed")
        self.assertIn("turned off", self.run_sh('monitor', 'ccmni2', '0', '', code=1))
        self.assertEqual((self.root / 'stopped').read_text(), "stop\n")


class Radio(Sandbox):
    mask = "00000001 00000002 8000004580000001 FFFFFFFFFFFFFFFFFFFFFFFF"

    def setUp(self):
        super().setUp()
        source = (HERE / "ultra-mobile").read_text()
        self.run_sh('-n', HERE / "ultra-mobile")
        # Isolate the network, UI and modem tools even when ash uses built-in applets.
        source = source.replace('PATH=/usr/sbin:/usr/bin:/sbin:/bin', 'PATH=./bin:/usr/bin:/bin')
        for name in ['id', 'uname', 'pidof', 'logger', 'sleep', 'ping', 'ifup']:
            source = source.replace(name + ' ', './bin/' + name + ' ')
        source = source.replace('/proc/device-tree/compatible', './board').replace('/proc/cmdline', './cmd')
        source = source.replace('/sys/class/net/', './net/').replace('/tmp/telstra/', './')
        source = source.replace('/tmp/', './').replace('/usr/libexec/telstra/', './bin/')
        self.write('ultra-mobile', source.replace('/proc/sys/kernel/random/uuid','./uuid'))
        self.write('cmd', 'extra bootslot=a root=/dev/mmcblk0p28\n')
        self.write('board', 'telstra,meteor2\0mediatek,mt6890\0')
        self.write('bootguard.ok', '')
        self.write('OK', '')
        self.write('mode', '21\n')
        self.write('mask', self.mask + '\n')
        self.fake('id', 'echo 0')
        self.fake('uname', 'case "$1" in -m) echo aarch64;; -r) echo 6.12.122;; esac')
        self.fake('pidof', 'exit 0')
        self.fake('logger', 'echo "$*" >> log')
        self.fake('ifup', 'echo "$*" >> reconnect')
        self.fake('sleep', 'echo sample >> samples; [ -z "$SIGNAL" ] || kill -HUP "$PPID"')
        self.fake('uci', """
case "$3" in
    network.wan.proto) echo telstra;;
    network.wan.band_steer) echo "$STEER";;
    network.wan.band_mask) echo "$OVERRIDE";;
esac
""")
        self.fake('ping', """
[ "$*" = "-n -c 1 -W 2 -I ccmni2 192.0.2.2" ] || exit 1
[ -z "$DOWN" ] || exit 1
[ -z "$OUTAGE" ] || [ ! -f writes ] || exit 1
[ -z "$DROP" ] || [ "$(cat mode)" = 21 ] || exit 1
""")
        self.fake("telstra-at", """
case "$1" in
    'AT+CPIN?') echo "+CPIN: ${SIM:-READY}";;
    'AT+CGMR') echo "+CGMR: ${FW:-81107.7000.00.08.01.27},build";;
    'AT+COPS?') echo "+COPS: 0,2,22801,${ACT:-7}";;
    'AT+ECELL') echo "+ECELL: 1,${RAT:-13},A,1,228,01,${PCI:-17},0,0,-396,-40,0,0,0,0,${CH:-1500}";;
    'AT+ERAT?') echo "+ERAT: 0,0,$(cat mode),0";;
    'AT+EPBSEH?') echo "+EPBSEH: $(tr ' ' ',' < mask)";;
    *) exit 1;;
esac
""")
        self.fake("telstra-cli", """
case "$1" in
    --check_nw_status) echo MIPC_NW_REGISTER_STATE_HOME; exit;;
    --nw_radio_state_get) echo MIPC_NW_RADIO_STATE_ON; exit;;
esac
[ "$1" = --nw_set_rat ] || exit 1
echo "$2" >> writes
[ -z "$STUCK" ] || [ "$2" != 21 ] || exit 0
echo "$2" > mode
[ -z "$FAIL" ] || [ "$2" = 21 ] || exit 1
""")
        self.fake("telstra-bands", """
[ "$#" = 4 ] || exit 1
echo "$*" >> writes
echo "$*" > mask
""")

    def trial(self, kind="rat", value="3", probe="192.0.2.2", flag="--confirm", **kw):
        return self.run_sh("ultra-mobile", "try", kind, value, probe, flag, **kw)

    def writes(self):
        return (self.root / "writes").read_text().splitlines()

    def dashboard(self, proposal, code=0, **env):
        self.write("uuid", "01234567-89ab-cdef-0123-456789abcdef\n")
        self.fake("sleep", """
if [ "$1" = 1 ]; then
    mkdir ultrawrt-window/claim || exit 1
    printf '%s\\n' "$PROPOSAL" > ultrawrt-window/claim/request
fi
""")
        self.fake("flock", "exit 0")
        self.fake("ultra-cell", """
case "$1" in
    test) echo "+GTCELLLOCK: ${CAPS:-(0,1),(0,1),(0,1),(0-3279165),(0-1007)}";;
    read) echo "+GTCELLLOCK: $(cat cell)";;
    clear) echo clear >> writes; [ -n "$STUCK" ] || echo 0 > cell;;
    4|5) echo "$*" >> writes; echo "1,$(($1-4)),0,$2,$3" > cell;;
    *) exit 1;;
esac
""")
        self.write("cell",env.pop('INITIAL','0')+'\n')
        return self.run_sh("ultra-mobile","arm",proposal.split(':')[0],"192.0.2.2",
                           "--confirm",PROPOSAL=proposal,code=code,**env)

    def test_dashboard_bands(self):
        self.assertIn("radio=restored",self.dashboard("bands:3,7,33:1,32,33,64,65,78,96"))
        self.assertEqual(self.writes(),["00000001 00000002 0000004400000001 800000018000000180002001",self.mask])
        self.assertFalse((self.root/"ultrawrt-window").exists())

    def test_dashboard_rejects(self):
        for args in ["3:97", "2:78", "7,3:78", "3,3:78", "3:", "3:01", "3:1;id", "3:4:5", "3:0", "0:7"]:
            self.dashboard("bands:"+args,code=1)
            self.assertFalse((self.root/'writes').exists())

    def test_lte_lock(self):
        self.assertIn("radio=restored",self.dashboard("cell:4:1500:17"))
        self.assertEqual(self.writes(),['4 1500 17','clear'])

    def test_sa_lock(self):
        self.assertIn("radio=restored",self.dashboard("cell:5:640320:1007", ACT="11", RAT="11", CH="640320", PCI="1007"))
        self.assertEqual(self.writes(),['5 640320 1007','clear'])

    def test_lock_refused(self):
        for opts in [dict(ACT="13"), dict(CAPS="ERROR"), dict(CAPS="(0,1),(0,1),(0,1),(0-900),(0-503)"), dict(INITIAL="1,0,0,1500,17"),
                     dict(CH="1600"),dict(PCI="503"),dict(SIM="SIM PIN")]:
            self.dashboard("cell:4:1500:17",code=1,**opts)
            self.assertFalse((self.root/'writes').exists())
        self.dashboard("cell:4:1500:504",PCI="504",code=1)
        self.assertFalse((self.root/'writes').exists())

    def test_lock_restore_failed(self):
        self.dashboard("cell:4:1500:17",code=4,STUCK="1")
        self.assertEqual(self.writes(),['4 1500 17','clear','clear'])
        self.assertTrue((self.root/'ultrawrt-radio').is_dir())


    def test_diagnosis(self):
        for state, expected in [('SIM PIN', 'pin'), ('SIM PUK', 'puk'), ('NOT INSERTED', 'absent'),
                                ('READY', 'ready'), ('private', 'unknown')]:
            out = self.run_sh('ultra-mobile', 'status', SIM=state, ERROR='untrusted')
            self.assertIn("sim=" + expected, out)
            self.assertIn("wan=ccmni2", out)
            self.assertIn("ipv6_address_or_prefix=reported", out)
            self.assertNotRegex(out, r'private|untrusted|192\.0|db8')
            self.assertIn("ipv4_address=reported", out)
        # An IPv6-only link is usable, but must never claim an IPv4 address.
        out = self.run_sh('ultra-mobile', 'status', IPV6_ONLY='1')
        self.assertIn("wan=ccmni2", out)
        self.assertIn("ipv4_address=unknown", out)
        # An address on a link the kernel contradicts is not reported either.
        out = self.run_sh('ultra-mobile', 'status', ROUTE='eth0')
        self.assertIn("wan=down_or_unknown", out)
        self.assertIn("ipv4_address=unknown", out)
        self.assertFalse((self.root / "writes").exists())

    def test_refusals(self):
        for options in [
            dict(flag='yes'), dict(kind='nr'), dict(value='16'), dict(value='21'),
            dict(probe='abc'), dict(probe='224.0.0.1'), dict(DOWN='1'), dict(SIM='SIM PIN'),
            dict(STEER='1'), dict(OVERRIDE='A'), dict(DEVICE='eth0'), dict(FW='unknown'),
            dict(kind='lte', value='4'), dict(kind='lte', value='3,,7'),
            dict(kind='lte', value='3,65'), dict(kind='lte', value='3\n7')
        ]:
            self.trial(code=1, **options)
        self.write('sigs', 'changed\n')
        self.trial(code=1)
        self.assertFalse((self.root / 'writes').exists())
        self.assertFalse((self.root / 'ultrawrt-radio').exists())

    def test_modem_data_absent(self):
        (self.root / "OK").unlink()
        out = self.run_sh("ultra-mobile", "status")
        self.assertIn("netifd=MODEM_DATA_NOT_READY", out)
        self.trial(code=1)
        self.assertFalse((self.root / 'writes').exists())

    def test_wrong_slot(self):
        self.write('cmd', 'bootslot=b root=/dev/mmcblk0p41\n')
        self.trial(code=1)
        self.assertFalse((self.root / 'writes').exists())

    def test_busy(self):
        (self.root / 'ultrawrt-radio').mkdir()
        self.trial(code=1)
        self.assertFalse((self.root / 'writes').exists())
        self.assertTrue((self.root / 'ultrawrt-radio').is_dir())

    def test_finish(self):
        self.assertIn('radio=restored', self.trial())
        self.assertEqual(self.writes(), ['3', '21'])
        self.assertEqual(len((self.root / 'samples').read_text().splitlines()), 12)

    def test_loss(self):
        self.assertIn('radio=restored', self.trial(code=1, DROP='1'))
        self.assertEqual(self.writes(), ['3', '21'])
        self.assertEqual(len((self.root / 'samples').read_text().splitlines()), 3)

    def test_reconnect(self):
        self.assertIn("link=unverified", self.trial(code=3, OUTAGE="1"))
        self.assertFalse((self.root / "reconnect").exists())

    def test_stale_after_trial(self):
        self.assertIn("link=recovered", self.trial(code=1, STALE="1"))
        self.assertEqual((self.root / "reconnect").read_text().splitlines(), ["down", "up"])
        self.assertEqual(self.writes(), ["3", "21"])


    def test_no_ack(self):
        self.assertIn('radio=restored', self.trial(code=1, FAIL='1'))
        self.assertEqual(self.writes(), ['3', '21'])

    def test_hangup(self):
        self.assertIn('radio=restored', self.trial(code=2, SIGNAL='1'))
        self.assertEqual(self.writes(), ['3', '21'])

    def test_failed_rollback(self):
        self.trial(STUCK='1', code=4)
        self.assertEqual(self.writes(), ['3', '21', '21'])
        self.assertTrue((self.root / 'ultrawrt-radio').is_dir())

    def test_lte(self):
        self.trial('lte', '3,7,32,64')
        self.assertEqual(self.writes(), [self.mask.replace("8000004580000001", "8000004480000000"), self.mask])

    def test_bad_mask(self):
        self.write('mask', self.mask + '\n+EPBSEH: ' + self.mask)
        self.trial('lte', '3', code=1)
        self.assertFalse((self.root / 'writes').exists())


if __name__ == '__main__':
    unittest.main()
