# SPDX-License-Identifier: GPL-2.0-only
"""Unprivileged fixtures. Never open host procfs, sysfs or OpenWrt config."""
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path


class ProfileTest(unittest.TestCase):
    def write(self, path, value):
        f = self.root / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(value)
        return f

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "tmp").mkdir()
        self.lock = self.root / "tmp/ultrawrt-rps.lock"
        template = Path(__file__).with_name("profile.sh").read_text()
        fixture = re.sub(r"/(sys|proc|etc|tmp)/", r"./\1/", template)
        fixture = fixture.replace("PATH=/usr/sbin:/usr/bin:/sbin:/bin", "PATH=./bin:/bin:/usr/bin")
        # BusyBox standalone ash prefers its applets over the PATH doubles.
        fixture = fixture.replace("uname -r", "./bin/uname -r").replace("sleep 1", "./bin/sleep 1")
        self.write("script", fixture)
        self.write("proc/device-tree/compatible", "telstra,meteor2\0mediatek,mt6890\0")
        self.write("proc/cmdline", "root=/dev/mmcblk0p28 console=ttyS0 bootslot=a")
        self.write("proc/stat", "cpu0 1 2 3 4\n")
        self.write("proc/meminfo", "MemAvailable: 67000 kB\n")
        self.write("proc/softirqs", " NET_RX: 2 3 4 5\n")
        self.write("proc/interrupts", "74: 1 2 3 4 Level DPMAIF_AP\n223: 2 3 4 5 Level CCIF_AP_DATA\n")
        for n in (74, 223):
            self.write(f"proc/irq/{n}/smp_affinity", "00000002\n")
            self.write(f"proc/irq/{n}/effective_affinity", "2\n")
        self.write("sys/devices/system/cpu/online", "0-3\n")
        self.write("sys/class/ieee80211/phy7/index", "7")
        self.write("sys/class/net/eth0/speed", "2500\n")
        self.dev = "sys/class/net/ccmni8/"
        self.write(self.dev + "ifindex", "18")
        self.write(self.dev + "type", "519")
        self.write(self.dev + "queues/rx-0/rps_flow_cnt", "0")
        self.rps = self.write(self.dev + "queues/rx-0/rps_cpus", "4\n")
        self.other = self.write("sys/class/net/ccmni1/queues/rx-0/rps_cpus", "4\n")
        commands = {
            "uname": "echo 6.12.122-test",
            "ubus": "echo MOCK",
            "jsonfilter": """case "$2" in
                @.up) echo true ;;
                @.proto) echo telstra ;;
                @.l3_device) echo ccmni8 ;;
                *) exit 1 ;;
            esac""",
            "uci": 'echo 0',
            "tc": 'echo "qdisc fq_codel 0: root refcnt 2"',
            "ethtool": 'echo "generic-receive-offload: on"',
            "iw": """case "$1" in
                reg) echo 'country CH: DFS-ETSI' ;;
                phy) printf ' HE Iftypes: managed\\n HE160/5GHz\\n HE Iftypes: AP\\n HE40/HE80/5GHz\\n' ;;
            esac
            echo 'ssid PRIVATE_SAMPLE'""",
            "sleep": 'cat ' + self.dev + 'queues/rx-0/rps_cpus >> seen',
        }
        for name, command in commands.items():
            self.command(name, command)

    def command(self, name, content):
        self.write("bin/" + name, "#!/bin/sh\n" + content + "\n").chmod(0o700)

    def run_profile(self, *args, succeeds=False):
        shell = os.environ.get("PROFILE_SHELL", "/bin/sh")
        result = subprocess.run([shell, "script", *args], cwd=self.root,
                                capture_output=True, text=True, timeout=8)
        self.assertEqual(result.returncode == 0, succeeds, result)
        self.assertEqual(self.other.read_text(), "4\n")
        return result.stdout

    def trial(self, *args, **options):
        return self.run_profile("trial", "1", *args, "--experimental", **options)

    def test_readonly(self):
        self.rps.write_text("00000004\n")
        out = self.run_profile(succeeds=True)
        for field in ["irq=74", "irq=223", "offload=0", "HE80=advertised",
                      "HE160=?", "country CH:", "speed_Mbps=2500", "mobile=ccmni8"]:
            self.assertIn(field, out)
        self.assertNotIn("PRIVATE_SAMPLE", out)
        self.command("iw", "printf ' HE Iftypes: AP\\n HE160/5GHz\\n'")
        self.assertIn("HE160=advertised", self.run_profile("standard", succeeds=True))
        self.assertIn("rps=6", self.run_profile("plan", "performance", succeeds=True))
        self.assertEqual(self.rps.read_text(), "00000004\n")
        self.assertFalse(self.lock.exists())

    def test_reversible(self):
        for args, mask in [(("performance",), "6"), (("latency",), "2"),
                           (("eco",), "0"), (("custom", "a"), "a")]:
            with self.subTest(args=args):
                self.write("seen", "")
                self.assertIn("restored", self.trial(*args, succeeds=True))
                self.assertEqual((self.root / "seen").read_text(), mask + "\n")
                self.assertEqual(self.rps.read_text(), "4\n")
                self.assertFalse(self.lock.exists())

    def test_reject_arguments(self):
        for args in [("trial", "1", "eco"), ("trial", "301", "eco", "--experimental"),
                     ("trial", "0", "eco", "--experimental"), ("plan", "custom", "0f"),
                     ("plan", "custom", "1; touch BAD"), ("plan", "unknown")]:
            self.run_profile(*args)
        self.assertFalse((self.root / "BAD").exists())
        self.assertFalse((self.root / "seen").exists())

    def test_reject_system(self):
        for path, bad in [
            ("proc/device-tree/compatible", "telstra,meteor\0"),
            ("proc/cmdline", "root=/dev/mmcblk0p41 bootslot=b"),
            ("proc/interrupts", "74: 2 Level other, DPMAIF_AP\n223: 1 Level CCIF_AP_DATA\n"),
            ("proc/irq/74/smp_affinity", "1"), ("proc/irq/74/effective_affinity", "8"),
            ("sys/devices/system/cpu/online", "0-2"),
            (self.dev + "type", "1"), (self.dev + "queues/rx-0/rps_flow_cnt", "512"),
            ("bin/uci", "#!/bin/sh\necho 1"), ("bin/jsonfilter", "#!/bin/sh\necho eth0"),
            ("bin/tc", "#!/bin/sh\necho qdisc cake 0: root")]:
            with self.subTest(path=path):
                original = (self.root / path).read_text()
                self.write(path, bad)
                self.trial("eco")
                self.write(path, original)
        self.write("etc/config/sqm", "")
        self.trial("eco")
        self.assertFalse((self.root / "seen").exists())
        self.assertEqual(self.rps.read_text(), "4\n")

    def test_lock_and_custom_baseline(self):
        self.lock.mkdir()
        self.trial("eco")
        self.assertTrue(self.lock.exists())
        self.lock.rmdir()
        self.rps.write_text("b\n")
        self.trial("performance")
        self.assertEqual(self.rps.read_text(), "b\n")
        self.assertFalse((self.root / "seen").exists())

    def test_conflict(self):
        self.command("sleep", "echo 8 > " + self.dev + "queues/rx-0/rps_cpus")
        self.trial("performance")
        self.assertEqual(self.rps.read_text(), "8\n")
        self.assertFalse(self.lock.exists())

    def test_link_loss(self):
        self.command("sleep", "echo 1 > " + self.dev + "type")
        self.trial("eco")
        self.assertEqual(self.rps.read_text(), "4\n")
        self.assertFalse(self.lock.exists())

    def test_ifindex_change(self):
        self.command("sleep", "echo 55 > " + self.dev + "ifindex")
        self.trial("performance")
        self.assertEqual(self.rps.read_text(), "6\n")
        self.assertFalse(self.lock.exists())

    def test_signal(self):
        self.command("sleep", "kill -TERM \"$PPID\"")
        self.trial("latency")
        self.assertEqual(self.rps.read_text(), "4\n")
        self.assertFalse(self.lock.exists())


if __name__ == "__main__":
    unittest.main()
