# SPDX-License-Identifier: GPL-2.0-only
"""Explicit local integration test. Short-lived TLS certificate for localhost only."""
import contextlib
import http.server
import json
import os
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
from pathlib import Path


class Endpoint(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_HEAD(self):
        self.send_response(200)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *args):
        pass


def main():
    if sys.argv[1:] != ["--execute"]:
        raise SystemExit("Pass --execute for a loopback-only integration test")
    with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as stack:
        cert, key = Path(tmp) / "localhost.crt", Path(tmp) / "localhost.key"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                        "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost",
                        "-keyout", key, "-out", cert], check=True, stderr=subprocess.DEVNULL)
        host = "127.0.0.1"
        plain, tls = [stack.enter_context(http.server.ThreadingHTTPServer((host, 0), Endpoint))
                      for _ in range(2)]
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert, key)
        tls.socket = context.wrap_socket(tls.socket, server_side=True)
        for server in (plain, tls):
            threading.Thread(target=server.serve_forever, daemon=True).start()
            stack.callback(server.shutdown)
        with socket.socket() as sock:
            sock.bind((host, 0))
            port = str(sock.getsockname()[1])
        proc = subprocess.Popen(["iperf3", "-s", "-B", host, "-p", port],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            tool = Path(__file__).with_name("measure.py")
            result = subprocess.run(
                [sys.executable, "-I", "-B", tool, "--ip", host, "--host", "localhost",
                 "--http-port", str(plain.server_port), "--https-port", str(tls.server_port),
                 "--iperf-port", port, "--idle", "0", "1", "--repeat", "1", "--label", "reference",
                 "--load-seconds", "5", "--mbps", "1", "--accept-load", "--execute"],
                text=True, stdout=subprocess.PIPE, timeout=90,
                env={**os.environ, "SSL_CERT_FILE": str(cert)})
            report = json.loads(result.stdout)
            summary = report["summary"]
            print(f'loopback: {len(report["rows"])} observations, {len(summary)} groups')
            if proc.poll() is not None or result.returncode or len(summary) != 22 or any(
                    not row["n"] or row["failed"] for row in summary):
                raise SystemExit("Incomplete local trial")
        finally:
            proc.terminate()
            proc.wait(timeout=5)


if __name__ == "__main__":
    main()
