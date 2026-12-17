# SPDX-License-Identifier: GPL-2.0-only
"""Linux platform adapter for the shared UltraWRT desktop engine."""
import ipaddress
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys

if not getattr(sys, 'frozen', False) and not (Path(__file__).parent / 'desktop').is_dir():
    _root = str(Path(__file__).resolve().parents[2])
    if _root not in sys.path:
        sys.path.insert(0, _root)

from desktop import core_engine

RES = Path(__file__).resolve().parent / 'resources'

if sys.platform.startswith('linux'):
    os.umask(0o077)


def local(args, timeout=30):
    p = subprocess.run(args, capture_output=True, timeout=timeout)
    return p.returncode, p.stdout.decode('utf8', 'replace').strip()


def adapters(root=Path('/sys/class/net')):
    result = []
    for idx, name in socket.if_nameindex():
        port = root / name
        try:
            if not (port / 'device').exists() or (port / 'wireless').exists() or (port / 'phy80211').exists():
                continue
            if (port / 'type').read_text().strip() != '1':
                continue
            if (port / 'operstate').read_text().strip() != 'up' or (port / 'carrier').read_text().strip() != '1':
                continue
            result.append({'id': idx, 'name': name})
        except OSError:
            continue
    return result


def discover(idx):
    name = socket.if_indextoname(int(idx))
    core_engine.check(shutil.which('ip'), 'Installez iproute2.|Install iproute2.')
    try:
        local(['ping', '-6', '-I', name, '-c', '2', '-W', '1', 'ff02::1'], 5)
    except (OSError, subprocess.TimeoutExpired):
        pass
    rc, raw = local(['ip', '-j', '-6', 'neigh', 'show', 'dev', name])
    core_engine.check(not rc, 'Lecture IPv6 impossible|IPv6 lookup failed')
    neighbors = set()
    for row in json.loads(raw):
        if row.get('dev', name) != name or not row.get('lladdr'):
            continue
        states = row.get('state', [])
        if isinstance(states, str):
            states = [states]
        if not {x.upper() for x in states}.intersection({'REACHABLE', 'STALE', 'DELAY', 'PROBE'}):
            continue
        try:
            ip = ipaddress.IPv6Address(row['dst'].split('%')[0])
            if ip.is_link_local:
                neighbors.add(str(ip))
        except (ValueError, KeyError):
            continue
    return sorted(neighbors)


def prerequisites():
    missing = [x for x in ('docker', 'git', 'curl', 'openssl', 'shasum', 'bash', 'tar', 'gzip', 'rsync', 'make') if not shutil.which(x)]
    core_engine.check(not missing, 'Outils absents • ' + ', '.join(missing) + '|Missing tools • ' + ', '.join(missing))
    rc, _ = local(['docker', 'info'], 45)
    core_engine.check(rc == 0, 'Démarrez Docker|Start Docker')


def build_command(folder, sdk, parsed_kit):
    args = ['/bin/bash', str(RES / 'build.sh'), str(folder.resolve()), str(sdk.resolve()), str(RES)]
    if parsed_kit is not None:
        source, trusted, revision = parsed_kit
        args.extend([str(source), str(trusted), revision])
    return args


BUILD_LABEL = 'Docker'
POPEN_KWARGS = {}

core_engine.export(globals())
