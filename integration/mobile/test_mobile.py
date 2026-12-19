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

    def run_sh(self, *args, code=0, stdin=None, **env):
        p = subprocess.run([SHELL, *args], cwd=self.root, input=stdin,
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
json_get_vars() { apn=$APN; rat_mode=$RAT; band_mask=$MASK; band_mask_hw=$MASK_HW; cell_lock=$CELL_LOCK; probe_ipv4=$PROBE; }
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
            ('PROBE', '10.0.0.1\ntext', 'BAD_PROBE'), ('PROBE', 'example.org', 'BAD_PROBE'),
            ('CELL_LOCK', '4:1850:235', 'MODEM_DATA_NOT_READY'),
            ('CELL_LOCK', '3:1850:235', 'BAD_CELL_LOCK'),
            ('CELL_LOCK', '4:1850:235;id', 'BAD_CELL_LOCK')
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

    def guide(self, entry, **kwargs):
        path = self.root / "ultra-mobile"
        path.write_text(path.read_text().replace("[ -t 0 ] && [ -t 1 ]", "true"))
        return self.run_sh("ultra-mobile", "guide", "192.0.2.2", stdin=entry, **kwargs)

    def test_guide_requires_terminal_and_confirmation(self):
        self.run_sh("ultra-mobile", "guide", "192.0.2.2", stdin="3:78\nTRY\n", code=1)
        self.guide("3:78\nNO\n")
        self.guide("3:78;echo\nTRY\n", code=1)
        self.guide("3:78\nTRY\n", STEER='1', code=1)
        self.assertFalse((self.root / "writes").exists())

    def test_guide_restores_before_next_trial(self):
        out = self.guide("3,7:78\nTRY\n3:78\nTRY\n\n")
        self.assertEqual(out.count("probe_replies=12/12"), 2)
        self.assertEqual(out.count("radio=restored"), 2)
        self.assertLess(out.index("radio=restored"), out.index("2/6 LTE"))
        self.assertEqual(self.writes()[1::2], [self.mask, self.mask])
        self.assertNotEqual(self.writes()[0], self.writes()[2])

    def test_guide_stops_on_outage(self):
        out = self.guide("3,7:78\nTRY\n3:78\nTRY\n", code=3, OUTAGE="1")
        self.assertIn("link=unverified", out)
        self.assertNotIn("2/6 LTE", out)
        self.assertEqual(self.writes()[1:], [self.mask])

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
        for opts in [dict(CAPS="ERROR"), dict(CAPS="(0,1),(0,1),(0,1),(0-900),(0-503)"), dict(INITIAL="1,0,0,1500,17"),
                     dict(CH="1600"),dict(PCI="503"),dict(SIM="SIM PIN")]:
            self.dashboard("cell:4:1500:17",code=1,**opts)
            self.assertFalse((self.root/'writes').exists())
        # 5G SA lock must still be refused when modem is on 5G NSA (act=13)
        self.dashboard("cell:5:640320:1007",code=1,ACT="13",RAT="11",CH="640320",PCI="1007")
        self.assertFalse((self.root/'writes').exists())
        self.dashboard("cell:4:1500:504",PCI="504",code=1)
        self.assertFalse((self.root/'writes').exists())

    def test_nsa_anchor_and_mtk_emmchlck(self):
        # Real AW1000 Ultra T750 uses AT+EMMCHLCK with +ECELL rat=7 and supports LTE anchor lock on 5G NSA (act=13).
        self.fake("flock", "exit 0")
        self.fake("ultra-cell", """
case "$1" in
    test) echo "+EMMCHLCK: (0-1),(0,2,7),(0,1),(0-46589),(0-511)";;
    read) echo "+EMMCHLCK: $(cat cell)";;
    clear) echo clear >> writes; echo 0 > cell;;
    4) echo "$*" >> writes; echo "1,7,0,$2,$3,0" > cell;;
    *) exit 1;;
esac
""")
        self.write("cell", "0\n")
        out = self.run_sh("ultra-mobile", "try", "cell", "4:1850:235", "192.0.2.2", "--confirm",
                          ACT="13", RAT="7", CH="1850", PCI="235")
        self.assertIn("radio=restored", out)
        self.assertEqual(self.writes(), ["4 1850 235", "clear"])

    def test_apply_persistent_commit_and_rollback(self):
        self.fake("uci", """
case "$1:$2:$3" in
    -q:get:network.wan.proto) echo telstra;;
    -q:get:network.wan.band_steer) echo "$STEER";;
    -q:get:network.wan.band_mask) cat uci_mask 2>/dev/null;;
    -q:get:network.wan.band_mask_hw) cat uci_hw 2>/dev/null;;
    -q:get:network.wan.rat_mode) cat uci_rat 2>/dev/null;;
    -q:get:network.wan.cell_lock) cat uci_lock 2>/dev/null;;
    set:network.wan.band_mask_hw=*) printf '%s\\n' "${2#*=}" > uci_hw;;
    set:network.wan.band_mask=*) printf '%s\\n' "${2#*=}" > uci_mask;;
    set:network.wan.rat_mode=*) printf '%s\\n' "${2#*=}" > uci_rat;;
    set:network.wan.cell_lock=*) printf '%s\\n' "${2#*=}" > uci_lock;;
    -q:delete:network.wan.cell_lock) rm -f uci_lock;;
    -q:delete:network.wan.band_mask) rm -f uci_mask;;
    commit:network:*) echo commit >> uci_commits;;
esac
""")
        # 8-hex LTE mask from real AW1000 Ultra T750 must normalize cleanly and persist on apply
        self.write("mask", "0000009a 00000091 080000D5 080800D5000001A000007000\n")
        out = self.run_sh("ultra-mobile", "apply", "bands", "3,7:78", "192.0.2.2", "--confirm")
        self.assertIn("radio=applied", out)
        self.assertIn("persistent=yes", out)
        self.assertEqual((self.root/"uci_hw").read_text().strip(), "0000009A 00000091 080000D500000000 080800D5000001A000007000")
        self.assertEqual((self.root/"uci_mask").read_text().strip(), "0000009A 00000091 0000004400000000 000000000000000000002000")
        # Re-enabling a previously disabled band (B1, n28) works because band_mask_hw is preserved
        out2 = self.run_sh("ultra-mobile", "apply", "bands", "1,3,7:28,78", "192.0.2.2", "--confirm")
        self.assertIn("radio=applied", out2)
        # If probe drops during apply, it rolls back and does NOT overwrite UCI
        before_rat = (self.root/"uci_rat").read_text() if (self.root/"uci_rat").exists() else None
        out3 = self.run_sh("ultra-mobile", "apply", "rat", "15", "192.0.2.2", "--confirm", code=1, DROP="1")
        self.assertIn("radio=restored", out3)
        self.assertEqual((self.root/"uci_rat").read_text() if (self.root/"uci_rat").exists() else None, before_rat)
        # Reset bands restores full hardware mask and clears network.wan.band_mask
        out4 = self.run_sh("ultra-mobile", "reset-bands", "--confirm")
        self.assertIn("bands=reset", out4)
        self.assertFalse((self.root/"uci_mask").exists())
        self.assertEqual((self.root/"uci_rat").read_text().strip(), "21")

    def test_lock_restore_failed(self):
        self.dashboard("cell:4:1500:17",code=4,STUCK="1")
        self.assertEqual(self.writes(),['4 1500 17','clear','clear'])
        self.assertTrue((self.root/'ultrawrt-radio').is_dir())


    def test_diagnosis(self):
        for state, expected in [('SIM PIN', 'pin'), ('SIM PUK', 'puk'), ('NOT INSERTED', 'absent'),
                                ('PH-NET PIN', 'network_code'), ('PH-NETSUB PUK', 'subset_code'),
                                ('PH-SP PIN', 'provider_code'), ('PH-CORP PUK', 'corporate_code'),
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


class Tune(Sandbox):
    def setUp(self):
        super().setUp()
        source = (HERE / "ultra-tune").read_text()
        self.run_sh('-n', HERE / "ultra-tune")
        source = source.replace('PATH=/usr/sbin:/usr/bin:/sbin:/bin', 'PATH=./bin:/usr/bin:/bin')
        source = source.replace('/proc/interrupts', './interrupts')
        source = source.replace('/proc/irq/', './irq/')
        source = source.replace('/proc/sys/', './sysproc/')
        source = source.replace('/sys/class/net/', './net/')
        source = source.replace('/etc/init.d/firewall', './bin/fw-init')
        source = source.replace('/etc/crontabs', './crontabs')
        source = source.replace('/etc/init.d/cron', './bin/cron-init')
        self.write('ultra-tune', source)
        self.write('interrupts',
                   '240: 10 0 0 0 GICv3 226 Level CCIF_AP_DATA\n'
                   '241: 0 0 0 0 GICv3 227 Level CCIF0_AP\n'
                   '243: 0 10 0 0 GICv3 241 Level DPMAIF_AP\n'
                   '245: 50 0 0 0 GICv3 426 Level 15100000.ethernet\n'
                   '246: 50 0 0 0 GICv3 434 Level 15100000.ethernet\n'
                   '256: 20 0 0 0 MSI 1 Edge mt7915e\n'
                   '257: 20 0 0 0 MSI 2 Edge mt7915e\n')
        for irq in (240, 241, 243, 245, 246, 256, 257):
            self.write(f'irq/{irq}/smp_affinity', '1\n')
        for f, val in [
            ('sysproc/net/ipv4/tcp_available_congestion_control', 'reno bbr cubic\n'),
            ('sysproc/net/ipv4/tcp_congestion_control', 'cubic\n'),
            ('sysproc/net/core/rps_sock_flow_entries', '0\n'),
            ('sysproc/net/core/rmem_max', '212992\n'),
            ('sysproc/net/core/wmem_max', '212992\n'),
            ('sysproc/net/core/netdev_max_backlog', '1000\n'),
            ('sysproc/net/ipv4/tcp_rmem', '4096 131072 4194304\n'),
            ('sysproc/net/ipv4/tcp_wmem', '4096 65536 4194304\n'),
            ('sysproc/net/ipv4/tcp_fastopen', '1\n'),
            ('sysproc/net/ipv4/tcp_mtu_probing', '0\n'),
            ('net/ccmni1/queues/rx-0/rps_cpus', '0\n'),
            ('net/ccmni1/queues/rx-0/rps_flow_cnt', '0\n'),
            ('net/eth1/queues/rx-0/rps_cpus', '0\n'),
            ('net/eth1/queues/rx-0/rps_flow_cnt', '0\n'),
            ('net/phy0-ap0/queues/rx-0/rps_cpus', '0\n'),
            ('net/phy0-ap0/queues/rx-0/rps_flow_cnt', '0\n'),
            ('net/phy1-ap0/queues/rx-0/rps_cpus', '0\n'),
            ('net/phy1-ap0/queues/rx-0/rps_flow_cnt', '0\n'),
        ]:
            self.write(f, val)
        for q in range(16):
            self.write(f'net/eth1/queues/tx-{q}/xps_cpus', '0\n')
        self.write('uci_offload', '0\n')
        self.fake('uci', r"""
case "$1:$2:$3" in
    -q:get:network.wan.perf_profile) cat uci_prof 2>/dev/null;;
    -q:get:network.wan.cake_ul_kbit) cat uci_cake 2>/dev/null;;
    -q:get:firewall.@defaults\[0\].flow_offloading) cat uci_offload 2>/dev/null;;
    set:network.wan.perf_profile=*) printf '%s\n' "${2#*=}" > uci_prof;;
    set:network.wan.cake_ul_kbit=*) printf '%s\n' "${2#*=}" > uci_cake;;
    -q:delete:network.wan.cake_ul_kbit) rm -f uci_cake;;
    set:firewall.@defaults\[0\].flow_offloading=*) printf '%s\n' "${2#*=}" > uci_offload;;
    commit:*) echo "$2" >> uci_commits;;
esac
""")
        self.fake('tc', 'echo "$*" >> tc_calls')
        self.fake('fw-init', 'echo "$*" >> fw_reloads')

    def test_profiles_irq_rfs_xps_bbr_and_cake(self):
        out = self.run_sh('ultra-tune', 'set', 'balanced')
        self.assertIn('profile=balanced', out)
        # IRQ affinity balanced across all 4 cores
        self.assertEqual((self.root/'irq/245/smp_affinity').read_text().strip(), '1')
        self.assertEqual((self.root/'irq/246/smp_affinity').read_text().strip(), '4')
        self.assertEqual((self.root/'irq/243/smp_affinity').read_text().strip(), '2')
        self.assertEqual((self.root/'irq/240/smp_affinity').read_text().strip(), '2')
        self.assertEqual((self.root/'irq/256/smp_affinity').read_text().strip(), '4')
        self.assertEqual((self.root/'irq/257/smp_affinity').read_text().strip(), '8')
        # BBR + RFS + XPS + buffers
        self.assertEqual((self.root/'sysproc/net/ipv4/tcp_congestion_control').read_text().strip(), 'bbr')
        self.assertEqual((self.root/'sysproc/net/core/rps_sock_flow_entries').read_text().strip(), '32768')
        self.assertEqual((self.root/'net/ccmni1/queues/rx-0/rps_flow_cnt').read_text().strip(), '4096')
        self.assertEqual([(self.root/f'net/eth1/queues/tx-{q}/xps_cpus').read_text().strip() for q in range(16)],
                         ['1', '2', '4', '8'] * 4)
        self.assertIn('qdisc replace dev ccmni1 root fq_codel', (self.root/'tc_calls').read_text())
        self.assertEqual((self.root/'uci_offload').read_text().strip(), '0')

        # Throughput enables flow_offloading
        self.run_sh('ultra-tune', 'set', 'throughput')
        self.assertEqual((self.root/'uci_offload').read_text().strip(), '1')
        self.assertIn('reload', (self.root/'fw_reloads').read_text())

        # Lowlatency disables flow_offloading and switches to CAKE with optional shaping
        self.write('tc_calls', '')
        self.run_sh('ultra-tune', 'set', 'lowlatency', '80000')
        self.assertEqual((self.root/'uci_offload').read_text().strip(), '0')
        self.assertIn('root cake bandwidth 80000kbit diffserv4 nat wash', (self.root/'tc_calls').read_text())

        # Invalid profile refused
        self.run_sh('ultra-tune', 'set', 'turbo', code=1)

        # TTL mangle (nftables) set + clear + reject invalid
        self.fake('nft', 'echo "$*" >> nft_calls; case "$*" in *"-f -"*) cat >> nft_calls;; esac')
        out = self.run_sh('ultra-tune', 'ttl', '65')
        self.assertIn('ttl_fix=65', out)
        self.assertIn('ip ttl set 65', (self.root/'nft_calls').read_text())
        self.assertIn('ip6 hoplimit set 65', (self.root/'nft_calls').read_text())
        out = self.run_sh('ultra-tune', 'ttl', 'off')
        self.assertIn('ttl_fix=0', out)
        self.run_sh('ultra-tune', 'ttl', '42', code=1)

        # DMZ / IP Passthrough UCI rule + strict RFC1918 & anti-lockout checks
        self.fake('uci', r"""
case "$1:$2" in
    -q:get)
        case "$3" in
            network.lan.ipaddr) echo 192.168.1.1;;
            firewall.@defaults\[0\].flow_offloading) echo 0;;
        esac;;
    -q:delete) echo "del:$3" >> uci_dmz;;
    set:*) echo "set:$2" >> uci_dmz;;
    commit:*) echo "commit:$2" >> uci_dmz;;
esac
""")
        out = self.run_sh('ultra-tune', 'dmz', '192.168.1.50')
        self.assertIn('dmz=192.168.1.50', out)
        dmz_log = (self.root / 'uci_dmz').read_text()
        self.assertIn("set:firewall.ultrawrt_dmz.dest_ip=192.168.1.50", dmz_log)
        out = self.run_sh('ultra-tune', 'dmz', 'off')
        self.assertIn('dmz=off', out)
        self.assertIn('del:firewall.ultrawrt_dmz', (self.root / 'uci_dmz').read_text())
        for bad_ip in ('192.168.1.1', '8.8.8.8', '192.168.1.255', '127.0.0.1'):
            self.run_sh('ultra-tune', 'dmz', bad_ip, code=1)

        # Nightly schedule preserves existing cron jobs and uses RTC-safe reboot delay
        cdir = self.root / 'crontabs'
        cdir.mkdir()
        (cdir / 'root').write_text('30 1 * * * /bin/true # user-job\n')
        out = self.run_sh('ultra-tune', 'schedule', 'reboot', '4')
        self.assertIn('schedule=reboot:4', out)
        cron_txt = (cdir / 'root').read_text()
        self.assertIn('# user-job', cron_txt)
        self.assertIn('0 4 * * * [ -d /tmp/ultrawrt-radio ] || (sleep 70 && touch /etc/banner && /sbin/reboot) # ultrawrt-schedule', cron_txt)
        out = self.run_sh('ultra-tune', 'schedule', 'off', '4')
        self.assertIn('schedule=off:4', out)
        self.assertIn('# user-job', (cdir / 'root').read_text())
        self.assertNotIn('# ultrawrt-schedule', (cdir / 'root').read_text())
        self.run_sh('ultra-tune', 'schedule', 'reboot', '25', code=1)

        # Easy Wi-Fi UCI setup with hex decoding and key/country validation
        self.fake('wifi', 'echo "$*" >> wifi_reloads')
        self.fake('uci', r"""
case "$1:$2" in
    -q:get)
        case "$3" in
            network.lan.ipaddr) echo 192.168.1.1;;
            firewall.@defaults\[0\].flow_offloading) echo 0;;
        esac;;
    set:wireless.*) printf '%s\n' "$2" >> uci_wifi;;
    commit:wireless) echo "commit:wireless" >> uci_wifi;;
esac
""")
        out = self.run_sh('ultra-tune', 'wifi', 'on', 'CH', '4d6169736f6e3547', '4162636431323334')
        self.assertIn('wifi=on', out)
        self.assertNotIn('4162636431323334', out)
        wlog = (self.root / 'uci_wifi').read_text()
        self.assertIn('wireless.radio0.country=CH', wlog)
        self.assertIn('wireless.default_radio0.encryption=sae-mixed', wlog)
        self.assertIn('wireless.default_radio0.disabled=0', wlog)
        self.assertIn('reload', (self.root / 'wifi_reloads').read_text())
        out = self.run_sh('ultra-tune', 'wifi', 'off')
        self.assertIn('wifi=off', out)
        self.run_sh('ultra-tune', 'wifi', 'on', 'ZZ', '4d6169736f6e', '4162636431323334', code=1)
        self.run_sh('ultra-tune', 'wifi', 'on', 'CH', '4d6169736f6e', '31323334', code=1)

    def test_bench_latency_jitter_and_grade(self):
        self.write('net/ccmni2/statistics/rx_dropped', '0\n')
        self.write('net/ccmni2/statistics/tx_dropped', '1\n')
        self.fake('ping', """
case "$*" in
  *"-c 1 "*) echo "64 bytes from 192.0.2.2: seq=0 ttl=56 time=180.0 ms"; exit 0;;
esac
for t in 18.2 19.0 20.1 18.5 19.4 21.0 18.9 19.1 20.4 18.7; do
  echo "64 bytes from 192.0.2.2: seq=1 ttl=56 time=$t ms"
done
""")
        out = self.run_sh('ultra-tune', 'bench', '192.0.2.2')
        self.assertIn('samples=10', out)
        self.assertIn('loss_pct=0', out)
        self.assertIn('grade=A', out)
        self.assertIn('recommendation=throughput_or_balanced', out)
        # Reject invalid/loopback/hostname probes
        for bad in ('127.0.0.1', '224.0.0.1', 'example.org', ''):
            self.run_sh('ultra-tune', 'bench', bad, code=1)


    def test_e5g_and_ca_switch_cli_and_window(self):
        # Verify ultra-radio grammar accepts e5g and ca actions and rejects invalid ones
        self.fake('jsonfilter', r"""
key=${3#@.}
sed -n 's/.*"'"$key"'":"\([^"]*\)".*/\1/p'
""")
        win_dir = self.root / 'window'
        win_dir.mkdir(exist_ok=True)
        (win_dir / 'ready').write_text('radio ' + 'a' * 32 + '\n')
        radio = (Path(__file__).resolve().parent / 'ultra-radio').read_text()
        radio = radio.replace('/tmp/ultrawrt-window', str(win_dir)).replace(
            'PATH=/usr/sbin:/usr/bin:/sbin:/bin', f'PATH={self.bin}:/usr/bin:/bin'
        )
        self.write('ultra-radio-test', radio)
        (self.root / 'ultra-radio-test').chmod(0o755)
        for prop, ok in [
            ('e5g:7', True), ('e5g:3', True), ('e5g:9', False),
            ('ca:1', True), ('ca:0', True), ('ca:2', False),
            ('apn:internet:0', True), ('apn:gprs.swisscom.ch:1', True), ('apn:-bad:0', False),
            ('dmz:192.168.1.50', True), ('dmz:0', True), ('dmz:bad', False),
            ('schedule:reconnect:4', True), ('schedule:off:0', True), ('schedule:reboot:25', False),
            ('wifi:off', True), ('wifi:on:CH:4d6169736f6e:4162636431323334', True), ('wifi:on:ZZ:4d61:4162636431323334', False),
            ('sms-del:12', True), ('sms-del:9999', False),
            ('ttl:65', True), ('ttl:0', True), ('ttl:99', False),
            ('bench:1.1.1.1', True), ('bench:bad', False),
            ('reconnect:0', True), ('radio-reset:0', True),
        ]:
            (win_dir / 'claim/request').unlink(missing_ok=True)
            if (win_dir / 'claim').is_dir():
                (win_dir / 'claim').rmdir()
            res = subprocess.run(
                ['/bin/sh', str(self.root / 'ultra-radio-test'), 'call', 'trial'],
                input=f'{{"proposal":"{prop}","window":"{"a"*32}"}}\n',
                text=True, capture_output=True, check=True, env={**os.environ, 'PATH': f'{self.bin}:/usr/bin:/bin'}
            )
            self.assertEqual(res.stdout.strip(), f'{{"queued":{"true" if ok else "false"}}}')

    def test_wifi_rpc_without_window(self):
        self.fake('jsonfilter', r"""
key=${3#@.}
sed -n 's/.*"'"$key"'":"\([^"]*\)".*/\1/p'
""")
        self.fake('ultra-tune', 'echo "$#:$*" >> tune_calls; [ ! -e tune_fails ]')
        radio = (Path(__file__).resolve().parent / 'ultra-radio').read_text()
        busy = self.root / 'wifi.lock'
        self.write('wifi-rpc', radio.replace('/tmp/ultrawrt-wifi.lock', str(busy))
                   .replace('/tmp/ultrawrt-window', str(self.root / 'no-window'))
                   .replace('PATH=/usr/sbin:/usr/bin:/sbin:/bin', f'PATH={self.bin}:/usr/bin:/bin'))

        def call(settings, method='wifi', key='settings'):
            return subprocess.run(['/bin/sh', str(self.root / 'wifi-rpc'), 'call', method], cwd=self.root,
                                  input=f'{{"{key}":"{settings}"}}\n', text=True, capture_output=True)
        calls = self.root / 'tune_calls'
        good = 'on:CH:4d6169736f6e:4162636431323334'
        for settings in ('', 'on', 'off:1', 'on:CH:4d:41626364', 'on:ch:4d61:4162636431323334',
                         good + ';reboot', good + ' x', 'dmz:192.168.1.50', 'wifi:off', good + '41' * 60):
            res = call(settings)
            self.assertEqual((res.returncode, res.stdout.strip()), (0, '{"applied":false}'), settings)
        self.assertEqual(call('off', key='proposal').stdout.strip(), '{"applied":false}')
        self.assertFalse(calls.exists())
        for settings in (good, 'off'):
            res = call(settings)
            self.assertEqual(res.stdout.strip(), '{"applied":true}')
            self.assertNotIn('4162636431323334', res.stdout + res.stderr)
        self.assertEqual(calls.read_text().splitlines(), ['5:wifi on CH 4d6169736f6e 4162636431323334', '2:wifi off'])
        self.assertFalse(busy.exists())
        (self.root / 'tune_fails').touch()
        self.assertEqual(call('off').stdout.strip(), '{"applied":false}')
        self.assertFalse(busy.exists())
        calls.unlink()
        busy.mkdir()
        self.assertEqual(call('off').stdout.strip(), '{"applied":false}')
        self.assertFalse(calls.exists())
        # Other settings still need the console window.
        self.assertEqual(call('wifi:off', 'trial', 'proposal').stdout.strip(), '{"queued":false}')
        self.assertEqual(call('off', 'other').returncode, 1)


if __name__ == '__main__':
    unittest.main()
