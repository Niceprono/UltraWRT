# SPDX-License-Identifier: GPL-2.0-only
"""Run the real worker against a private OpenWrt layout and fake service commands."""
import json
import os
from pathlib import Path
import socket
import struct
import subprocess
import tempfile
import time
import unittest

SRC = Path(__file__).resolve().parents[1]/'integration/shield'


class Shield(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        p = self.p = Path(tmp.name)
        self.runtime = p/'ultrawrt-shield'
        self.runtime.mkdir(mode=0o700)
        (self.runtime/'worker').write_text(str(os.getpid()))
        self.conf = p/'dnsmasq.cfg123.d'
        self.conf.mkdir(mode=0o755)
        self.conf.chmod(0o755)
        self.live = self.conf/'90-ultrawrt-shield.conf'
        self.base = p/'dnsmasq.conf.cfg123'
        self.base.write_text(f'conf-dir={self.conf}\n')
        (p/'cmdline').write_text('bootslot=a root=/dev/mmcblk0p28')
        (p/'compatible').write_bytes(b'telstra,meteor2\0mediatek,mt6890\0')
        self.busy = os.environ.get('UW_BUSYBOX')
        if self.busy:
            for app in 'sh timeout cat grep awk wc ls ln head mkdir mv cp rm tr cut mktemp date'.split():
                (p/app).symlink_to(self.busy)
        self.cmd('nslookup', 'test ! -e fail-probe && echo "Address: 192.0.2.45"')
        self.cmd('init', 'echo "$*" >> calls; test ! -f fail-restart || { rm fail-restart; exit 1; }')
        self.cmd('dnsmasq', 'test ! -e bad-config')
        self.cmd('ultra-adguard', 'case "$1" in status) echo ready;; ready) test ! -e down;; esac')
        self.cmd('ultra-shield-lists', '''echo "$1" >> downloads
test ! -e offline || exit 1
printf 'ads.example.org\\nblocked.example.net\\ntracker.ads.example.org\\n' > "$2"''')
        self.cmd('ultra-shield-stats', 'case "$1" in json) echo null;; *) echo "$1" >> stats;; esac')
        self.cmd('jsonfilter', 'exec python3 -c \'import sys,json; print(json.load(sys.stdin)[sys.argv[1][2:]])\' "$3"')
        self.cmd('sleep', ':')
        for name, dst in (('ultra-shield','ultra-shield'),('shield.rpc','rpc')):
            code = (SRC/name).read_text().replace('PATH=/usr', f'PATH={p}:/usr')
            code = (code.replace('/proc/cmdline',str(p/'cmdline'))
                    .replace('/proc/device-tree/compatible',str(p/'compatible'))
                    .replace('/var/run/dnsmasq/ultra-shield',str(p/'log'))
                    .replace('/etc/ultrawrt-shield',str(p/'settings'))
                    .replace('/etc/init.d/dnsmasq',str(p/'init'))
                    .replace('/tmp/ultrawrt-shield',str(self.runtime))
                    .replace('/var/etc/dnsmasq.conf.',str(p/'dnsmasq.conf.'))
                    .replace('/tmp/dnsmasq.',str(p/'dnsmasq.'))
                    .replace('timeout 3 nslookup',f'timeout 3 {p}/nslookup')
                    .replace('sleep 1;',f'{p}/sleep 1;')
                    .replace('$3==0',f'$3=={os.getuid()}')
                    .replace('\twatch)', '\tstep) process;;\n\twatch)'))
            self.cmd(dst, code.split('\n',1)[1])

    def cmd(self, name, script):
        path = self.p/name
        sh = self.p/'sh' if self.busy else '/bin/sh'
        path.write_text(f'#!{sh}\n{script}\n')
        path.chmod(0o700)

    def run_cmd(self, *args, data=None, ok=True):
        r = subprocess.run([self.p/args[0], *args[1:]], cwd=self.p, text=True,
                           input=data, capture_output=True, timeout=15)
        self.assertEqual(r.returncode == 0, ok, (r.stderr, args))
        return r.stdout

    def state(self):
        return json.loads(self.run_cmd('rpc','call','status'))

    def step(self):
        self.run_cmd('ultra-shield','step')

    def send(self, op, profile='standard', allow='', deny='', auto='0', history='0', queued=True):
        args = dict(action=op,profile=profile,allow=allow,deny=deny,auto=auto,history=history)
        answer = self.run_cmd('rpc','call','submit',data=json.dumps(args))
        self.assertEqual(json.loads(answer), {'queued':queued}, args)
        if queued:
            self.assertTrue(self.state()['busy'])
            self.step()
            return self.state()

    def test_defaults_and_access(self):
        self.assertEqual(set(json.loads(self.run_cmd('rpc','list'))),{'status','submit'})
        self.run_cmd('rpc','call','exec',ok=False)
        self.step()
        self.assertFalse(self.state()['enabled'])
        self.assertFalse((self.p/'calls').exists() or (self.p/'downloads').exists())
        (self.p/'cmdline').write_text('bootslot=b root=/dev/mmcblk0p41')
        self.send('enable', queued=False)
        self.run_cmd('ultra-shield','step',ok=False)
        (self.p/'cmdline').write_text('bootslot=a root=/dev/mmcblk0p28')
        (self.p/'compatible').write_text('qualcomm,aw1000')
        self.send('enable', queued=False)
        self.assertFalse(self.live.exists())

    def test_reject_untrusted_input(self):
        for bad in ('bad.domain\n','x.lan','my.local','localhost','http://host.org','a,b.c',
                    'a..com','10.1.1.1','-x.net','y-.net','..','a.com/','d.tld;id','x.test',
                    'a.com,','a.com,a.com','*.example.org','a'*64+'.org','x.home.arpa','x.in-addr.arpa',
                    ','.join('x%d.org'%i for i in range(65))):
            self.send('enable',allow=bad,queued=False)
        self.send('enable',allow='a.org',deny='a.org',queued=False)
        self.send('enable',profile='adguard',history='1',queued=False)
        self.send('enable',profile='path',queued=False)
        self.send('enable',auto='2',queued=False)
        self.send('other',queued=False)
        self.assertFalse(self.live.exists() or (self.p/'calls').exists())

    def test_rules_and_updates(self):
        result = self.send('enable','strict','tracker.ads.example.org','my.example.org','1','1')
        self.assertTrue(result['active'] and result['enabled'] and result['history'])
        self.assertEqual(result['rules'],3)
        old = self.live.read_text()
        self.assertIn('server=/tracker.ads.example.org/#',old)
        self.assertIn('local=/my.example.org/',old)
        self.assertNotIn('local=/tracker.ads.example.org/',old)
        self.assertIn('log-queries=extra',old)
        self.step()
        self.assertIn('collect', (self.p/'stats').read_text())
        self.send('clear')
        self.assertIn('reset', (self.p/'stats').read_text())
        (self.p/'offline').touch()
        self.assertEqual(self.send('refresh')['error'],'download')
        self.assertEqual(old,self.live.read_text())
        self.assertTrue(self.state()['active'])
        (self.p/'offline').unlink()
        (self.runtime/'updated').write_text('1')
        (self.runtime/'retry').unlink()
        self.step()
        self.assertEqual((self.p/'downloads').read_text().splitlines(), ['strict']*3)
        self.assertEqual(self.state()['error'],'')

    def test_pause_and_disable(self):
        self.send('enable')
        self.assertNotIn('log-queries',self.live.read_text())
        self.assertGreater(self.send('pause')['paused'],890)
        self.assertFalse(self.live.exists())
        (self.runtime/'pause').write_text('1')
        self.step()
        self.assertTrue(self.state()['active'])
        self.assertFalse(self.send('disable')['enabled'])
        self.assertFalse(self.live.exists())
        self.assertFalse((self.runtime/'standard.list').exists())
        self.assertEqual((self.p/'downloads').read_text(),'standard\n')

    def test_retries_offline(self):
        self.send('enable', auto='1')
        (self.p/'offline').touch()
        (self.runtime/'updated').write_text('1')
        for delay in (300,600,1200,2400,4800,9600,19200,21600,21600):
            (self.runtime/'retry').unlink(missing_ok=True)
            self.step()
            self.assertEqual(int((self.runtime/'backoff').read_text()),delay)
            calls = (self.p/'downloads').read_text()
            self.step()
            self.assertEqual(calls,(self.p/'downloads').read_text())
            self.assertTrue(self.state()['active'])
        (self.p/'offline').unlink()
        self.send('refresh')
        self.assertFalse((self.runtime/'backoff').exists())

    def test_stale_worker_and_writable_directory(self):
        self.conf.chmod(0o777)
        self.assertEqual(self.send('enable')['error'],'conflict')
        self.conf.chmod(0o755)
        self.assertTrue(self.send('enable')['active'])
        (self.runtime/'worker').write_text('0')
        self.assertFalse(self.state()['active'])
        self.send('disable',queued=False)

    def test_rollback(self):
        self.send('enable')
        old = self.live.read_text()
        for file,code in [('bad-config','invalid'), ('fail-restart','dns')]:
            (self.p/file).touch()
            state = self.send('enable','family',deny='more.example.org')
            self.assertEqual(state['error'],code)
            self.assertEqual(state['profile'],'standard')
            self.assertTrue(state['active'])
            self.assertEqual(self.live.read_text(),old)
            (self.p/file).unlink(missing_ok=True)
        (self.p/'fail-probe').touch()
        self.step()
        self.assertFalse(self.live.exists())
        self.assertEqual(self.state()['error'],'recovered')

    def test_adguard_fallback(self):
        self.assertTrue(self.send('enable','adguard')['active'])
        self.assertIn('no-resolv\nserver=127.0.0.1#5354',self.live.read_text())
        self.assertFalse((self.p/'downloads').exists())
        (self.p/'down').touch()
        self.step()
        self.assertEqual(self.state()['error'],'recovered')
        self.assertFalse(self.live.exists())
        self.assertEqual(self.send('enable','adguard')['error'],'adguard')

    def test_conflict_and_concurrent(self):
        self.run_cmd('ultra-shield','submit','enable','family','','','0','0')
        self.send('disable',queued=False)
        self.live.write_text('other service')
        self.step()
        self.assertEqual(self.state()['error'],'conflict')
        self.assertEqual(self.live.read_text(),'other service')
        self.live.unlink()
        (self.p/'dnsmasq.conf.other').touch()
        self.assertEqual(self.send('enable')['error'],'conflict')

    @unittest.skipUnless(os.environ.get('UW_DNSMASQ'), 'optional native dnsmasq')
    def test_resolver(self):
        self.assertTrue(self.send('enable',allow='shop.ads.example.org',deny='my.example.org')['active'])
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
            sock.bind(('127.0.0.1',0))
            port=sock.getsockname()[1]
        # Separate local DNS port, no system config, upstream, WAN or DHCP.
        with subprocess.Popen([os.environ['UW_DNSMASQ'],'--no-daemon','--no-resolv','--no-hosts',
                               '--bind-interfaces','--listen-address=127.0.0.1','--port='+str(port),
                               '--conf-file='+str(self.base)],stdout=subprocess.DEVNULL,
                              stderr=subprocess.PIPE) as daemon:
            try:
                def query(name,typ=1):
                    data=struct.pack('!HHHHHH',123,256,1,0,0,0)
                    data+=b''.join(bytes([len(x)])+x.encode() for x in name.split('.'))
                    data+=struct.pack('!BHH',0,typ,1)
                    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
                        s.settimeout(2)
                        s.sendto(data,('127.0.0.1',port))
                        return s.recv(1024)
                time.sleep(.2)
                if daemon.poll() is not None:
                    self.fail(daemon.stderr.read())
                for name in ['ads.example.org','a.ads.example.org','my.example.org']:
                    for typ in [1,28]:
                        self.assertEqual(query(name,typ)[3]&15,3)
                # The exception uses normal resolvers. No upstream in this test.
                self.assertNotEqual(query('shop.ads.example.org')[3]&15,3)
                self.assertIn(socket.inet_aton('192.0.2.45'),query('ultrawrt-shield-probe.test'))
            finally:
                daemon.terminate()


if __name__=='__main__':
    unittest.main()
