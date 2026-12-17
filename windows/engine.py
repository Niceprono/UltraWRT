# SPDX-License-Identifier: GPL-2.0-only
"""Windows platform adapter for the shared UltraWRT desktop engine."""
import json
import os
from pathlib import Path
import subprocess
import sys

if not getattr(sys, 'frozen', False) and not (Path(__file__).parent / 'desktop').is_dir():
    _root = str(Path(__file__).resolve().parents[1])
    if _root not in sys.path:
        sys.path.insert(0, _root)

from desktop import core_engine

RES = Path(__file__).resolve().parent / 'resources'
SYS = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32'
_NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


def local(args, timeout=30):
    p = subprocess.run(args, capture_output=True, timeout=timeout, creationflags=_NO_WINDOW)
    return p.returncode, p.stdout.decode('utf8', 'replace').strip()


def ps(script):
    rc, s = local([
        str(SYS / 'WindowsPowerShell/v1.0/powershell.exe'),
        '-NoProfile', '-NonInteractive', '-Command',
        '[Console]::OutputEncoding=[Text.UTF8Encoding]::new();' + script,
    ])
    core_engine.check(not rc, 'Windows • réseau|Windows • network')
    return s


def adapters():
    raw = ps("Get-NetAdapter -Physical | Where-Object {$_.Status -eq 'Up' -and $_.MediaType -eq '802.3'} | ForEach-Object { [pscustomobject]@{id=$_.ifIndex;name=$_.Name} | ConvertTo-Json -Compress }")
    return [json.loads(l) for l in raw.splitlines() if l.startswith('{')]


def discover(idx):
    idx = int(idx)
    local([str(SYS / 'ping.exe'), '-6', '-n', '2', '-w', '900', 'ff02::1%' + str(idx)])
    raw = ps("Get-NetNeighbor -AddressFamily IPv6 -InterfaceIndex %d -ErrorAction SilentlyContinue | Where-Object {$_.IPAddress -like 'fe80:*' -and $_.State -notin 'Unreachable','Incomplete','Permanent'} | ForEach-Object {$_.IPAddress}; exit 0" % idx)
    return sorted(set(x.split('%')[0] for x in raw.splitlines() if x.startswith('fe80:')))


def wsl(args, timeout=45):
    return local([str(SYS / 'wsl.exe'), '-d', 'Ubuntu', '--exec', *args], timeout)


def prerequisites():
    core_engine.check((SYS / 'wsl.exe').exists(), 'WSL absent|WSL missing')
    rc, out = wsl(['bash', '-c', 'for x in python3 git docker openssl curl shasum; do command -v "$x" >/dev/null || echo "$x"; done; docker info >/dev/null && echo READY'])
    core_engine.check(not rc and out == 'READY', 'Ubuntu WSL 2, Docker Desktop et outils requis. Voir Aide.|Ubuntu WSL 2, Docker Desktop and tools required. See Help.')


def build_command(folder, sdk, parsed_kit):
    def linux_path(p):
        rc, path = wsl(['wslpath', '-a', str(p.resolve())])
        core_engine.check(not rc and path.startswith('/'), 'Chemin WSL incorrect|Invalid WSL path')
        return path

    args = [str(SYS / 'wsl.exe'), '-d', 'Ubuntu', '--exec', 'bash',
            linux_path(RES / 'build.sh'), linux_path(folder), linux_path(sdk), linux_path(RES)]
    if parsed_kit is not None:
        source, trusted, revision = parsed_kit
        args.extend([linux_path(source), linux_path(trusted), revision])
    return args


BUILD_LABEL = 'WSL • Docker'
POPEN_KWARGS = {'creationflags': _NO_WINDOW}

core_engine.export(globals())
