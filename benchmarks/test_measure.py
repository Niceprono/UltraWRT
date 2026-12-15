# SPDX-License-Identifier: GPL-2.0-only
"""Pure tests of benchmarks/measure.py. No network, no subprocess required."""
import contextlib
import importlib.util
import io
import json
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

spec = importlib.util.spec_from_file_location("measure", Path(__file__).with_name("measure.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
CLI = "--ip 192.0.2.1 --host perf.example --label reference".split()


class MeasurementTest(unittest.TestCase):
    def test_plan_no_network(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), patch.object(m, "run") as run:
            self.assertEqual(m.main(CLI + ["--mbps", "4"]), 0)
            run.assert_not_called()
        plan = json.loads(out.getvalue())
        self.assertFalse(plan["executed"])
        self.assertEqual(plan["nominal_load_MB"], 60)
        self.assertEqual(plan["nominal_idle_s"], 525)
        self.assertNotIn("perf.example", out.getvalue())

    def test_validation(self):
        for suffix in ["--repeat 0", "--idle 1 1", "--host bad/host", "--ip ::",
                       "--host bad@example", "--http-port 65536", "--mbps 10 --execute",
                       "--router fe80::1%eth0", "--mbps 1 --load-seconds 1"]:
            with self.subTest(suffix=suffix), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    m.arguments(CLI + suffix.split())

    def test_percentiles(self):
        for n, expected in [(1, (None, None)), (19, (None, None)), (20, (19, None)),
                            (99, (95, None)), (100, (95, 99))]:
            rows = [dict(idle_s=5, metric="tcp_ms", value=x)
                    for x in list(range(1, n + 1)) + [None]]
            rows.append(dict(idle_s=0, metric="tcp_ms", value=None))
            s, missing = m.stats(rows)
            self.assertEqual((s["p95"], s["p99"]), expected)
            self.assertEqual(s["median"], (n + 1) / 2)
            self.assertEqual(s["failed"], 1)
            self.assertIsNone(missing["median"])

    def test_new_idle_for_each_metric(self):
        a = m.arguments(CLI + "--idle 0 1 --repeat 2 --tests tcp dns".split())
        with patch.object(m.time, "sleep") as sleep, patch.object(m, "dial") as dial, \
                patch.object(m.socket, "getaddrinfo") as dns:
            rows = m.run(a)
        self.assertEqual([c.args[0] for c in sleep.call_args_list], [0, 0, 1, 1] * 2)
        self.assertEqual(dial.call_count, 4)
        self.assertEqual(dns.call_count, 4)
        self.assertEqual(len(rows), 8)

    def test_keepalive_reuses_verified_socket(self):
        a = m.arguments(CLI)
        tls = MagicMock()
        events = []

        def response(conn):
            self.assertIs(conn.sock, tls.wrap_socket.return_value)
            self.assertEqual(conn.auto_open, 0)
            events.append("head")
            return True

        with patch.object(m, "head", side_effect=response), patch.object(m, "dial") as dial, \
                patch.object(m.time, "sleep", side_effect=events.append):
            m.idle_probe(a, "keepalive", 20, tls)
            tls.wrap_socket.assert_called_once_with(dial.return_value, server_hostname=a.host)
        self.assertEqual(events, ["head", 20, "head"])

    def test_closed_keepalive(self):
        with patch.object(m, "head", return_value=False), patch.object(m, "dial"):
            with self.assertRaises(ValueError):
                m.idle_probe(m.arguments(CLI), "keepalive", 0, MagicMock())

    def test_error_is_counted_and_redacted(self):
        out = io.StringIO()
        with patch.object(m, "dial", side_effect=TimeoutError("private trace")), \
                contextlib.redirect_stdout(out):
            status = m.main(CLI + "--tests tcp --repeat 1 --idle 0 --execute".split())
        self.assertEqual(status, 1)
        self.assertNotIn("private trace", out.getvalue())
        self.assertNotIn("192.0.2.1", out.getvalue())
        self.assertEqual(json.loads(out.getvalue())["summary"][0]["failed"], 1)

    def test_cpu(self):
        a = {"cpu": (500, 120)}
        self.assertEqual(m.cpu_usage(a, {"cpu": (600, 180)}, "cpu"), 40)
        self.assertIsNone(m.cpu_usage(a, a, "cpu"))
        self.assertIsNone(m.cpu_usage(a, a, "cpu0"))

    def test_iperf_receiver(self):
        report = {"sender": False, "seconds": 10, "bits_per_second": 8e6, "jitter_ms": .1,
                  "lost_percent": 1, "packets": 1000}
        end = {"sum_received": report}
        self.assertEqual(m.throughput(end, True), {"Mbps": 8, "jitter_ms": .1, "loss_pct": 1})
        self.assertEqual(m.throughput({"sum_received": dict(report, sender=True)}, False), {"Mbps": 8})
        for field, bad in [("sender", True), ("packets", 0), ("lost_percent", 120),
                           ("jitter_ms", float("nan"))]:
            with self.assertRaises(ValueError):
                m.throughput({"sum_received": dict(report, **{field: bad})}, True)

    def test_only_probe_during_load(self):
        args = m.arguments(CLI + "--mbps 10".split())
        events = [dict(event="interval", data={"sum": {"end": t, "bytes": b}})
                  for t, b in ((1, 10), (2, 0), (10, 10))]
        info = {"sender": False, "seconds": 10, "bits_per_second": 7e6}
        events.append(dict(event="end", data={"sum_received": info}))
        proc = MagicMock()
        proc.wait.return_value = 0
        proc.stdout = io.StringIO("".join(json.dumps(e) + "\n" for e in events))
        with patch.object(m.subprocess, "Popen", return_value=proc) as start, \
                patch.object(m, "dial", side_effect=TimeoutError):
            data, probes = m.load(args, False, True)
        self.assertEqual(probes, [None])
        self.assertEqual(data["Mbps"], 7)
        self.assertIn("-R", start.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
