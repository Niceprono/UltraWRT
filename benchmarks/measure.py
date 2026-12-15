#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Client-side, opt-in benchmark of one operator-controlled endpoint."""
import argparse
import collections
import http.client
import ipaddress
import json
import math
import re
import shutil
import socket
import ssl
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

IDLE = ("dns", "tcp", "http", "https", "keepalive")
ERRORS = (OSError, http.client.HTTPException, ValueError, KeyError, TypeError,
          subprocess.SubprocessError)


def arguments(argv):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ip", required=True, help="numeric unicast IP of your test server")
    p.add_argument("--host", required=True, help="DNS name for OS lookup, Host and verified TLS")
    p.add_argument("--label", required=True, choices=("reference", "candidate"))
    p.add_argument("--http-port", type=int, default=80)
    p.add_argument("--https-port", type=int, default=443)
    p.add_argument("--idle", type=int, nargs="+", default=[0, 5, 30])
    p.add_argument("--repeat", type=int, default=3)
    p.add_argument("--tests", nargs="+", choices=IDLE, default=IDLE)
    p.add_argument("--timeout", type=int, default=50, help="per socket operation, seconds")
    p.add_argument("--mbps", type=int, help="enable TCP/UDP upload and download, one stream")
    p.add_argument("--load-seconds", type=int, default=10)
    p.add_argument("--iperf-port", type=int, default=5201)
    p.add_argument("--router", help="optional local IPv6 link-local address with %%interface")
    p.add_argument("--key", type=Path)
    p.add_argument("--known-hosts", type=Path)
    p.add_argument("--accept-load", action="store_true")
    p.add_argument("--execute", action="store_true", help="otherwise just print a plan")
    a = p.parse_args(argv)
    try:
        ip = ipaddress.ip_address(a.ip)
    except ValueError:
        p.error("invalid IP")
    if ip.is_unspecified or ip.is_multicast or "%" in a.ip or a.ip == "255.255.255.255":
        p.error("unicast address required")
    a.family = socket.AF_INET if ip.version == 4 else socket.AF_INET6
    if (len(a.host) > 253 or not re.search("[A-Za-z]", a.host) or
            any(not re.fullmatch("[a-zA-Z0-9]([a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?", s)
                for s in a.host.split("."))):
        p.error("use a DNS name, no URL, token, port or credentials")
    if not all(1 <= x <= 65535 for x in (a.http_port, a.https_port, a.iperf_port)):
        p.error("invalid port")
    if (not 1 <= a.repeat <= 500 or not 1 <= a.timeout <= 120 or
            not all(0 <= x <= 3600 for x in a.idle) or
            len(set(a.idle)) != len(a.idle) or len(a.idle) > 12 or
            len(set(a.tests)) != len(a.tests)):
        p.error("check idle periods (0..3600), repeat (1..500), timeout (1..120) and duplicates")
    if a.mbps is not None:
        if not (1 <= a.mbps <= 2500 and 5 <= a.load_seconds <= 120):
            p.error("load limits: 1..2500 Mbps, 5..120 seconds")
        if a.execute and (not a.accept_load or not shutil.which("iperf3")):
            p.error("load requires --accept-load and iperf3 with --json-stream")
    if a.router is not None or a.key is not None or a.known_hosts is not None:
        if not (a.router and a.key and a.known_hosts and a.mbps):
            p.error("CPU measurement requires --mbps --router --key --known-hosts")
        addr, _, scope = a.router.partition("%")
        try:
            link_local = ipaddress.IPv6Address(addr).is_link_local
        except ValueError:
            link_local = False
        if not link_local or not re.fullmatch(r"[A-Za-z0-9_.-]{1,32}", scope):
            p.error("router must be a scoped IPv6 link-local address")
        if any(not x.is_file() or not re.fullmatch(r"[A-Za-z0-9_./-]+", str(x.resolve()))
               for x in (a.known_hosts, a.key)):
            p.error("provide existing key and pinned-hosts files with simple paths")
    return a


def stats(rows):
    groups = collections.defaultdict(list)
    for r in rows:
        groups[r["idle_s"], r["metric"]].append(r["value"])
    summary = []
    for (idle, metric), samples in groups.items():
        good = sorted(v for v in samples if v is not None)
        n = len(good)
        summary.append(dict(idle_s=idle, metric=metric, n=n, failed=len(samples) - n,
                            median=statistics.median(good) if n else None,
                            p95=good[math.ceil(n * .95) - 1] if n >= 20 else None,
                            p99=good[math.ceil(n * .99) - 1] if n >= 100 else None))
    return summary


def dial(a, port, timeout):
    # Bypass DNS, including reverse lookups and HTTP proxy settings.
    sock = socket.socket(a.family, socket.SOCK_STREAM)
    try:
        sock.settimeout(timeout)
        sock.connect((a.ip, port))
        return sock
    except BaseException:
        sock.close()
        raise


def head(conn):
    conn.request("HEAD", "/")
    response = conn.getresponse()
    response.read()
    if not 200 <= response.status < 300:
        raise ValueError("endpoint must answer HEAD / with 2xx")
    return not response.will_close


def idle_probe(a, name, pause, tls):
    port = a.http_port if name == "http" else a.https_port
    conn = http.client.HTTPConnection(a.host, port, timeout=a.timeout)
    conn.auto_open = 0  # never mask a lost keep-alive with an implicit reconnect

    def open_http():
        conn.sock = dial(a, port, a.timeout)
        if name != "http":
            conn.sock = tls.wrap_socket(conn.sock, server_hostname=a.host)

    try:
        if name == "keepalive":
            open_http()
            if not head(conn):
                raise ValueError("keep-alive unavailable")
        # Every individual metric gets its own idle interval, including DNS.
        time.sleep(pause)
        start = time.perf_counter()
        if name == "dns":
            socket.getaddrinfo(a.host, None, a.family, socket.SOCK_STREAM)
        elif name == "tcp":
            conn.sock = dial(a, port, a.timeout)
        else:
            if name != "keepalive":
                open_http()
            head(conn)
        return (time.perf_counter() - start) * 1000
    finally:
        conn.close()


def cpu_snapshot(a):
    if not a.router:
        return {}
    cmd = ["ssh", "-F", "/dev/null", "-6", "-T", "-i", str(a.key.resolve()),
           "-oBatchMode=yes", "-oIdentitiesOnly=yes", "-oHostKeyAlias=ultrawrt-a",
           "-oStrictHostKeyChecking=yes", "-oGlobalKnownHostsFile=/dev/null",
           "-oUserKnownHostsFile=" + str(a.known_hosts.resolve()), "-oHostKeyAlgorithms=ssh-ed25519",
           "-oForwardAgent=no", "-oPreferredAuthentications=publickey", "-oConnectTimeout=5",
           "root@" + a.router, "cat /proc/stat"]
    try:
        out = subprocess.check_output(cmd, timeout=8, text=True, stderr=subprocess.DEVNULL)
        readings = {}
        for line in out.splitlines():
            fields = line.split()
            if len(fields) >= 9 and re.fullmatch("cpu[0-3]?", fields[0]):
                ticks = [int(x) for x in fields[1:9]]
                readings[fields[0]] = (sum(ticks), ticks[3] + ticks[4])
        return readings
    except ERRORS:
        return {}


def cpu_usage(before, after, key):
    if key not in before or key not in after:
        return None
    total, idle = (y - x for x, y in zip(before[key], after[key]))
    if total <= 0 or not 0 <= idle <= total:
        return None
    return 100 * (total - idle) / total


def throughput(end, udp):
    r = end["sum_received"]
    # iperf3 3.18 TCP marks both sums with the *local* sender role on upload.
    # Select the receiver aggregate by key, not by the TCP sender flag.
    if (udp and r["sender"] is not False) or not r["seconds"] > 0:
        raise ValueError("receiver report missing")
    result = {"Mbps": r["bits_per_second"] / 1e6}
    if udp:
        if r["packets"] <= 0 or not 0 <= r["lost_percent"] <= 100:
            raise ValueError("invalid loss")
        result.update(jitter_ms=r["jitter_ms"], loss_pct=r["lost_percent"])
    if not all(math.isfinite(v) and v >= 0 for v in result.values()):
        raise ValueError("invalid measurement")
    return result


def load(a, udp, reverse):
    cmd = ["iperf3", "-c", a.ip, "-p", str(a.iperf_port), "-t", str(a.load_seconds),
           "--json-stream", "--forceflush", "-b", f"{a.mbps}M", "--connect-timeout", "5000"]
    if reverse:
        cmd.append("-R")
    if udp:
        cmd.extend(["-u", "-l", "1200"])
    end, probes = None, []
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    timer = threading.Timer(a.load_seconds + 20, proc.kill)
    timer.start()
    try:
        for line in proc.stdout:
            event = json.loads(line)
            if event["event"] == "end":
                end = event["data"]
            elif event["event"] == "interval":
                window = event["data"]["sum"]
                if window["bytes"] <= 0 or window["end"] >= a.load_seconds - .5:
                    continue
                # One bounded TCP handshake per active interval, no HTTP request.
                start = time.perf_counter()
                try:
                    with dial(a, a.https_port, .9):
                        probes.append((time.perf_counter() - start) * 1000)
                except OSError:
                    probes.append(None)
        if proc.wait() or end is None:
            raise ValueError("load failed")
        return throughput(end, udp), probes
    finally:
        timer.cancel()
        proc.stdout.close()
        if proc.poll() is None:
            proc.kill()
        proc.wait()


def run(a):
    rows = []
    tls = ssl.create_default_context() if {"https", "keepalive"}.intersection(a.tests) else None

    def record(metric, value, idle=None, error=None):
        rows.append(dict(repetition=i, idle_s=idle, metric=metric, value=value,
                         error=error if value is None else None))

    for i in range(1, a.repeat + 1):
        print(f"{i}/{a.repeat}", file=sys.stderr)
        for pause in a.idle:
            for name in a.tests:
                try:
                    record(name + "_ms", idle_probe(a, name, pause, tls), pause)
                except ERRORS as e:
                    record(name + "_ms", None, pause, type(e).__name__)
        if not a.mbps:
            continue
        for udp in (False, True):
            for reverse in (False, True):
                prefix = ("udp" if udp else "tcp") + ("_down_" if reverse else "_up_")
                before = cpu_snapshot(a)
                try:
                    data, probes = load(a, udp, reverse)
                except ERRORS as e:
                    for key in (["Mbps", "loss_pct", "jitter_ms"] if udp else ["Mbps"]):
                        record(prefix + key, None, error=type(e).__name__)
                    record(prefix + "connect_ms", None, error="NoLoad")
                    continue
                if a.router:
                    after = cpu_snapshot(a)
                    for key in ("cpu", "cpu0", "cpu1", "cpu2", "cpu3"):
                        record(prefix + key + "_pct", cpu_usage(before, after, key), error="MissingCPU")
                for key, value in data.items():
                    record(prefix + key, value)
                for value in probes or [None]:
                    record(prefix + "connect_ms", value, error="TCPFailure" if probes else "NoInterval")
    return rows


def main(argv):
    a = arguments(argv)
    result = dict(format="ultrawrt-benchmark-v1", label=a.label, executed=a.execute,
                  family=a.family.name, idle_s=a.idle, repeats=a.repeat, tests=a.tests,
                  socket_timeout_s=a.timeout, target_Mbps=a.mbps, router_cpu=bool(a.router),
                  load_s=a.load_seconds if a.mbps else None,
                  nominal_load_MB=(a.mbps or 0) * a.load_seconds * 4 * a.repeat / 8,
                  nominal_idle_s=sum(a.idle) * len(a.tests) * a.repeat)
    failed = False
    if a.execute:
        result["rows"] = run(a)
        result["summary"] = stats(result["rows"])
        failed = any(r["failed"] for r in result["summary"])
    print(json.dumps(result, allow_nan=False, indent=2))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
