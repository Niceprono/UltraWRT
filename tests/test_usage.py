# SPDX-License-Identifier: GPL-2.0-only
"""Real usage worker and WAN checks in a private, synthetic OpenWrt tree."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1] / 'integration'


class Usage(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.p = p = Path(tmp.name)
        self.now = 4000
        self.month = '202610'
        self.worker = None
        self.addCleanup(self.stop)
        self.shell = '/bin/sh'
        if os.getenv('UW_BUSYBOX'):
            for name in 'sh awk grep tr cat ls cp mv rm ln mkdir mktemp tail cut'.split():
                (p/name).symlink_to(os.environ['UW_BUSYBOX'])
            self.shell = str(p/'sh')
        for directory in ('proc/device-tree','etc','tmp','sys/class/net'):
            (p/directory).mkdir(parents=True)
        self.file('proc/cmdline','bootslot=a root=/dev/mmcblk0p28')
        (p/'proc/device-tree/compatible').write_bytes(b'telstra,meteor2\0mediatek,mt6890\0')
        self.file('warn_mb',1)
        self.file('checkpoint',0)
        self.file('dev','ccmni1')
        self.file('up','true')
        self.file('proto','telstra')
        self.file('pending','false')
        self.stats()
        self.tick_clock()
        self.fake('uci','cat "${3##*.}"')
        self.fake('timeout','shift 3; exec "$@"')
        self.fake('ifstatus','[ ! -e offline ] && [ "$1" = wan ] && echo synthetic')
        self.fake('jsonfilter',"""
read -r data
case "$3" in
    '@.proto'|'@.up'|'@.pending') cat "${3#@.}" ;;
    '@.l3_device') cat dev ;;
    *) exit 1 ;;
esac""")
        self.fake('ip',"""
case "$*" in
    '-6 addr '* ) echo "inet6 2001:db8::2/64" ;;
    '-6 route show default') [ -e noroute ] || echo "default dev $(cat dev)" ;;
    *) exit 1 ;;
esac""")
        lib = (ROOT/'mobile/wan.sh').read_text().replace('/sys/class/net/', './sys/class/net/')
        lib = lib.replace("ip -", "./ip -").replace("timeout -", "./timeout -")
        self.file('wan.sh',lib)
        script = (ROOT/'usage/ultra-usage').read_text().replace('PATH=/usr','PATH=.:/usr')
        script = (script.replace('/usr/libexec/telstra/wan.sh','./wan.sh')
                  .replace('/etc/ultra-usage.saved','./etc/saved')
                  .replace('/tmp/ultra-usage','./tmp/usage')
                  .replace('/proc/', './proc/').replace('/sys/', './sys/')
                  .replace('$(id -u)','0').replace('$(uname -m)','aarch64')
                  .replace('$3==0',f'$3=={os.getuid()}')
                  .replace('date -u +%Y%m','cat month').replace('date -u +%s','cat epoch')
                  .replace('sleep 30','echo tick; read -r ack || exit 0'))
        self.file('worker',script)

    def file(self, name, value):
        (self.p/name).write_text(str(value)+'\n')

    def fake(self, name, command):
        self.file(name, '#!/bin/sh\n'+command)
        (self.p/name).chmod(0o700)

    def stats(self, rx=9000000, tx=7000000, dev='ccmni1', idx=5):
        base='sys/class/net/'+dev+'/'
        (self.p/base/'statistics').mkdir(parents=True,exist_ok=True)
        for key,value in (('ifindex',idx),('carrier',1),('type',519),
                          ('statistics/rx_bytes',rx),('statistics/tx_bytes',tx)):
            self.file(base+key,value)

    def tick_clock(self):
        self.file('proc/uptime',f'{self.now}.02 0')
        self.file('month',self.month)
        self.file('epoch',1790812800+self.now)

    def cmd(self,arg,ok=True):
        res=subprocess.run([self.shell,'worker',arg],cwd=self.p,capture_output=True,
                           input='',text=True,timeout=5)
        self.assertEqual(res.returncode==0,ok,res.stderr)
        return res.stdout

    def stop(self):
        if self.worker:
            self.worker.stdin.close()
            self.worker.wait(timeout=5)
            self.worker.stdout.close()
            self.worker.stderr.close()
            self.worker=None

    def step(self,seconds=30):
        self.now+=seconds
        self.tick_clock()
        if self.worker is None:
            self.worker=subprocess.Popen([self.shell,'worker','watch'],cwd=self.p,text=True,
                                         stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                                         stderr=subprocess.PIPE)
        else:
            self.worker.stdin.write('next\n')
            self.worker.stdin.flush()
        if self.worker.stdout.readline()!='tick\n':
            self.fail(self.worker.stderr.read())
        return json.loads(self.cmd('status'))

    def test_budget_and_recovery(self):
        self.assertEqual(self.cmd('events'),'')
        self.assertEqual(json.loads(self.cmd('status')),{'monitor':'inactive'})
        self.assertFalse((self.p/'tmp/usage').exists())
        first=self.step()
        self.assertEqual((first['rx_bytes'],first['tx_bytes'],first['samples']),(0,0,0))
        self.stats(9700000,7100000)
        self.assertEqual(self.step()['level'],'near')
        self.stats(9700000,7300000)
        self.assertEqual(self.step()['level'],'reached')
        self.file('offline',1)
        self.assertEqual(self.step()['wan'],'unknown')
        (self.p/'offline').unlink()
        self.file('noroute',1)
        self.assertEqual(self.step()['wan'],'down')
        self.step()
        (self.p/'noroute').unlink()
        self.stats(20000000,40000000)
        s=self.step()
        self.assertEqual((s['rx_bytes'],s['tx_bytes'],s['samples']),(700000,300000,2))
        events=self.cmd('events')
        self.assertEqual([line.split()[1] for line in events.splitlines()],
                         ['budget_near','budget_reached','wan_down','wan_up'])
        for private in ['2001:db8','ccmni','synthetic']:
            self.assertNotIn(private,events+self.cmd('status'))
        self.assertFalse((self.p/'etc/saved').exists())

    def test_interface_reset_and_period(self):
        self.step()
        self.stats(9100000,7100000)
        self.assertEqual(self.step()['rx_bytes'],100000)
        for dev,idx,value in [('ccmni3',7,50000000),('ccmni3',8,60000000),
                              ('ccmni3',8,0)]:
            self.file('dev',dev)
            self.stats(value,value,dev,idx)
            self.assertEqual(self.step()['tx_bytes'],100000)
        self.stats(400,200,'ccmni3',8)
        self.assertEqual(self.step()['tx_bytes'],100200)
        self.stats(1000,500,'ccmni3',8)
        self.assertEqual(self.step(95)['tx_bytes'],100200)
        self.month='202609'
        self.assertEqual(self.step(),{'monitor':'check_clock'})
        self.month='202610'
        self.assertEqual(self.step()['tx_bytes'],100200)
        self.month='202611'
        s=self.step()
        self.assertEqual((s['rx_bytes'],s['tx_bytes'],s['samples']),(0,0,0))

    def test_checkpoint_and_restart(self):
        self.file('checkpoint',1)
        self.step()
        self.stats(9300000,7500000)
        self.step()
        saved=self.p/'etc/saved'
        self.assertFalse(saved.exists())
        self.assertEqual(self.step(86400)['checkpoint'],'ok')
        self.assertEqual(saved.stat().st_mode&0o777,0o600)
        content=saved.read_bytes()
        self.stats(9300100,7500200)
        self.assertEqual(self.step()['rx_bytes'],300100)
        self.assertEqual(saved.read_bytes(),content)
        self.stop()
        self.assertEqual(self.step()['rx_bytes'],300100)
        self.stop()
        (self.p/'tmp/usage/totals').unlink()
        self.assertEqual(self.step()['rx_bytes'],300000)
        self.assertEqual(saved.read_bytes(),content)

    def test_rejections(self):
        self.cmd('cutoff',ok=False)
        for what,bad,good in [('proc/cmdline','bootslot=b root=/dev/mmcblk0p41','bootslot=a root=/dev/mmcblk0p28'),
                             ('warn_mb','1+1',1),('warn_mb','09',1),('warn_mb','100000000',1),
                             ('checkpoint',2,0)]:
            self.file(what,bad)
            self.cmd('watch',ok=False)
            self.file(what,good)
        self.step()
        self.cmd('watch',ok=False)
        for dev in ('eth0','ccmni1/../../eth0','ccmni01;id'):
            self.file('dev',dev)
            self.assertEqual(self.step()['wan'],'unknown')
        self.file('dev','ccmni1')
        self.stats('1+2',3)
        self.assertEqual(self.step()['samples'],0)
        self.stop()
        (self.p/'tmp/usage').chmod(0o777)
        self.cmd('watch',ok=False)

    def test_bounded_events_and_no_save_by_default(self):
        self.file('warn_mb',0)
        self.step()
        for i in range(34):
            self.file('up','false' if i%2==0 else 'true')
            self.step(86400)
        self.assertEqual(len(self.cmd('events').splitlines()),32)
        self.assertFalse((self.p/'etc/saved').exists())


if __name__ == '__main__':
    unittest.main()
