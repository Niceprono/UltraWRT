# SPDX-License-Identifier: GPL-2.0-only
"""macOS platform adapter for the shared UltraWRT desktop engine."""
import ipaddress
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys

import paramiko

if not getattr(sys, 'frozen', False) and not (Path(__file__).parent / 'desktop').is_dir():
    _root = str(Path(__file__).resolve().parents[2])
    if _root not in sys.path:
        sys.path.insert(0, _root)

from desktop import core_engine

RES = Path(__file__).resolve().parent / 'resources'

if sys.platform == 'darwin':
    os.umask(0o077)
    _paths = [
        '/usr/bin', '/bin', '/usr/sbin', '/sbin',
        '/Applications/Docker.app/Contents/Resources/bin',
        '/opt/homebrew/bin', '/usr/local/bin',
    ]
    for _extra in (Path.home() / '.orbstack/bin', Path.home() / '.rd/bin'):
        if _extra.is_dir():
            _paths.append(str(_extra))
    os.environ['PATH'] = ':'.join(_paths)
    os.environ['QT_QPA_PLATFORM'] = 'cocoa'
    os.environ['QT_PLUGIN_PATH'] = str(Path(paramiko.__file__).resolve().parents[1] / 'PySide6/Qt/plugins')


def local(args, timeout=30):
    p = subprocess.run(args, capture_output=True, timeout=timeout)
    return p.returncode, p.stdout.decode('utf8', 'replace').strip()


def adapters():
    rc, raw = local(['/usr/sbin/networksetup', '-listallhardwareports'])
    core_engine.check(rc == 0, 'Réseau indisponible|Network unavailable')
    result = []
    for name, device in re.findall(r'Hardware Port:\s*([^\n]+)\nDevice:\s*(en\d+)\s*\n', raw):
        if re.search(r'wi[- ]?fi|airport|bluetooth|iphone|ipad|bridge|wireless|802\.11', name, re.I):
            continue
        code, status = local(['/sbin/ifconfig', device])
        if not code and 'status: active' in status and 'ether ' in status:
            try:
                idx = socket.if_nametoindex(device)
            except OSError:
                continue
            result.append({'id': idx, 'name': name + ' · ' + device})
    return result


def discover(idx):
    name = socket.if_indextoname(int(idx))
    core_engine.check(re.fullmatch(r'en\d+', name), 'Interface incorrecte|Invalid interface')
    try:
        local(['/sbin/ping6', '-c', '2', '-i', '1', 'ff02::1%' + name], 5)
    except (OSError, subprocess.TimeoutExpired):
        pass
    rc, raw = local(['/usr/sbin/ndp', '-an'])
    core_engine.check(not rc, 'Lecture IPv6 impossible|IPv6 lookup failed')
    neighbors = set()
    for line in raw.splitlines():
        parts = line.split()
        if len(parts) < 4 or parts[2] != name or 'permanent' in line or 'incomplete' in line:
            continue
        ip = parts[0].split('%')[0]
        try:
            if ipaddress.IPv6Address(ip).is_link_local:
                neighbors.add(ip)
        except ValueError:
            continue
    return sorted(neighbors)


def prerequisites():
    missing = [x for x in ('docker', 'git', 'curl', 'openssl', 'shasum', 'bash') if not shutil.which(x)]
    core_engine.check(not missing, 'Outils absents • ' + ', '.join(missing) + '|Missing tools • ' + ', '.join(missing))
    rc, _ = local(['/usr/bin/xcode-select', '-p'])
    core_engine.check(not rc, 'Outils en ligne de commande Apple requis|Apple Command Line Tools required')
    rc, _ = local(['docker', 'info'], 45)
    core_engine.check(rc == 0, 'Démarrez Docker (Docker Desktop, Lima, OrbStack ou Colima)|Start Docker (Docker Desktop, Lima, OrbStack or Colima)')


def build_command(folder, sdk, parsed_kit):
    args = ['/bin/bash', str(RES / 'build.sh'), str(folder.resolve()), str(sdk.resolve()), str(RES)]
    if parsed_kit is not None:
        source, trusted, revision = parsed_kit
        args.extend([str(source), str(trusted), revision])
    return args


BUILD_LABEL = 'Docker'
POPEN_KWARGS = {}

core_engine.export(globals())
