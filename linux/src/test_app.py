import unittest, tempfile, threading, hashlib
from unittest.mock import patch,Mock
from main import *
noop=lambda *args:None
class Fake:
    capacity='30547968'
    def guard(self,*a):return ORIG
    def run(self,cmd,f=None):
        if cmd=='cat /sys/class/block/mmcblk0/size':return self.capacity
        if 'count=33' in cmd:
            assert f'skip={int(self.capacity)-33} count=33' in cmd
        if f:
            f.write(b'x'*512*(34 if 'count=34' in cmd else 33 if 'count=33' in cmd else 1))
        elif cmd.startswith('dd'):return hashlib.sha256(b'x'*512*(34 if 'count=34' in cmd else 33)).hexdigest()
        else:return '1'
    def sha(self,n):return hashlib.sha256(b'x'*512).hexdigest()
_application=QApplication.instance() or QApplication([])
class Test(unittest.TestCase):
    def setUp(self):
        free=patch('engine.shutil.disk_usage',return_value=Mock(free=24*1024**3));free.start();self.addCleanup(free.stop)
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.p=Path(t.name);self.event=threading.Event()
    def backup(self,d):backup(d,self.p,'test',noop,self.event)
    def test_signed_kit_selection(self):
        kit=self.p/'kit'
        kit.mkdir()
        trust=self.p/'allowed_signers'
        trust.write_text('fixture')
        (kit/'untrusted').write_text('fixture')
        revision='a'*40
        self.assertEqual(kit_inputs(kit,trust,revision)[2], revision)
        self.assertRaises(Stop,kit_inputs,kit,kit/'untrusted',revision)
        self.assertRaises(Stop,kit_inputs,kit,trust,revision[:7])
        view=Window()
        self.assertEqual(view.kernel.currentIndex(), 0)
        self.assertIn('6.12.122', view.kernel.currentText())
        self.assertEqual(view.kernel.count(), 2)
        for i in range(view.kernel.count()):
            self.assertIn('6.12.122', view.kernel.itemText(i))
            self.assertNotIn('6.12.118', view.kernel.itemText(i))
        view.kernel.setCurrentIndex(1)
        view.language()
        self.assertEqual(view.kernel.currentIndex(),1)
        view.deleteLater()

    def test_wrong_kernel_blocks_commit(self):
        d=Mock()
        d.health.return_value=USED
        d.run.return_value='6.12.1220'
        with patch('engine.bound'),patch('engine.preflight'),patch('engine.switch') as change, \
                patch('engine.images',return_value={'kernel':'6.12.122','boot-A.img':'digest'}):
            self.assertRaises(Stop,finish,d,self.p,False)
            d.run.side_effect=lambda cmd: '6.12.122' if cmd=='uname -r' else "DISTRIB_RELEASE='25.12.7'"
            self.assertRaises(Stop,finish,d,self.p,False)
            change.assert_not_called()
            d.sha.return_value='digest'
            finish(d,self.p,False)
            change.assert_called_once_with(d,USED,ACTIVE)

    def test_valid(self):
        self.backup(Fake())
        self.assertEqual(55,len(verify(self.p,noop,self.event)['files']))
        self.assertRaises(Stop,self.backup,Fake())
        (self.p/'p4.img').write_bytes(b'oops')
        self.assertRaises(Stop,verify,self.p,noop,self.event)
    def test_backup_gpt_tail(self):
        d=Fake()
        for d.capacity in ('1','20365312;echo',''):
            self.assertRaises(Stop,self.backup,d)
            self.assertFalse((self.p/'backup.json').exists())
        d.capacity='20365312'
        self.backup(d)
        self.assertEqual(verify(self.p,noop,self.event)['sectors'],20365312)
        self.assertEqual((self.p/'gpt-end.img').stat().st_size,33*512)
    def test_cancel(self):
        self.event.set();self.assertRaises(Stop,self.backup,Fake())
        self.assertFalse((self.p/'backup.json').exists())
    def test_corrupt(self):
        d=Fake();d.sha=lambda n:'x'
        self.assertRaises(Stop,self.backup,d)
        self.assertFalse((self.p/'backup.json').exists())
    def test_wrong_board(self):
        d=Device(None);d.run=lambda cmd:'wrong'
        self.assertRaises(Stop,d.guard)
    def test_version(self):
        d=Mock()
        d.run.side_effect=["root=/dev/mmcblk0p41 bootslot=b\n4.19.190\nDISTRIB_DESCRIPTION='OpenWrt 19.07.7'\nDISTRIB_REVISION='rev-test'",'AT+CGMR\nMODEM-TEST\nOK']
        d.misc.return_value=ORIG
        self.assertEqual(details(d),['B','OpenWrt 19.07.7','rev-test','4.19.190','MODEM-TEST',ORIG])
    def test_slot(self):
        d=Mock();d.misc.side_effect=[ORIG,TRIAL]
        switch(d,ORIG,TRIAL)
        self.assertIn('seek=2056',d.run.call_args.args[0])
        d=Mock();d.misc.return_value=USED
        self.assertRaises(Stop,switch,d,ORIG,TRIAL);d.run.assert_not_called()
    def test_slot_a_only(self):
        w=Window()
        for i in range(2):
            for j in range(6):w.go(j);self.assertFalse(w.grab().isNull())
            w.checked='test';w.target.setCurrentIndex(1)
            self.assertFalse(w.write.isEnabled());self.assertFalse(w.test.isEnabled())
            w.target.setCurrentIndex(0);self.assertTrue(w.write.isEnabled())
            w.reset_pin();self.assertFalse(w.write.isEnabled())
            w.language()
    def test_bad_image(self):
        save(self.p/'images.json',{})
        (self.p/'boot-A.img').write_bytes(b'bad')
        self.assertRaises(Stop,images,self.p)
    def test_health_fail(self):
        d=Mock();d.health.side_effect=Stop('test')
        self.assertRaises(Stop,finish,d,self.p,False);d.run.assert_not_called()
    def test_transfer_and_trial(self):
        import engine
        self.backup(Fake())
        b=meta(self.p/'backup.json')
        src=self.p/'p41.img'
        new={}
        for name,size,sig in [('boot-A.img',32,b'ANDROID!'),('racine-A.img',256,b'hsqs')]:
            f=self.p/name
            with f.open('wb') as out:
                out.write(sig)
                out.truncate(size*Mi)
            new[name]=digest(f)
        host=self.p/'hote-a.known_hosts';host.write_text('fixture')
        save(self.p/'images.json',dict(new,kernel='6.12.122',openwrt='25.12.7',backup=digest(self.p/'backup.json'),host=digest(host)))
        class Router:
            def __init__(self):
                self.data=dict(b['files']);self.state=ORIG;self.writes=[];self.reboot=False
            def guard(self):return self.state
            def misc(self):return self.state
            def sha(self,n):return self.data[n]
            def run(self,cmd,upload=None):
                if upload:
                    with gzip.open(upload,'rb') as f:self.sent=hashlib.file_digest(f,'sha256').hexdigest()
                elif 'for app in blockdev' in cmd:return 'ready'
                elif 'for part in mmcblk0p26' in cmd:return 'idle'
                elif 'MemAvailable' in cmd or 'df -k' in cmd:return '1000000'
                elif cmd.startswith('set -o pipefail; zcat '):return self.sent
                elif 'seek=2056' in cmd:
                    assert TRIAL[16:] in cmd
                    self.state=TRIAL
                elif 'of="$p"' in cmd:
                    n=re.search('mmcblk0(p[0-9]+)',cmd)[1];self.data[n]=self.sent;self.writes.append(n)
                elif 'reboot' in cmd:self.reboot=True
                else:assert cmd.startswith('rm -f')
        d=Router()
        with patch.object(engine,'STOCK',digest(src)),patch.object(engine,'bound',return_value=b):
            manifest=digest(self.p/'images.json')
            self.assertRaises(Stop,deploy,d,self.p,True,noop,self.event)
            self.assertRaises(Stop,deploy,d,self.p,True,noop,self.event,'0'*64)
            with patch.object(d,'run',side_effect=Stop('lost connection')):
                self.assertRaises(Stop,deploy,d,self.p,True,noop,self.event,manifest)
            self.assertEqual((d.writes,d.state,d.reboot),([],ORIG,False))
            def interrupt(name,_):
                if name=='boot-A.img':self.event.set()
            self.assertRaises(Stop,deploy,d,self.p,False,interrupt,self.event)
            self.assertEqual((d.writes,d.state,d.reboot),([],ORIG,False))
            self.event.clear()
            deploy(d,self.p,False,noop,self.event)
            self.assertEqual((d.writes,d.state,d.reboot),([],ORIG,False))
            deploy(d,self.p,True,noop,self.event,manifest)
            self.assertEqual((d.writes,d.state,d.reboot),(['p26','p28'],TRIAL,True))
            self.assertEqual(d.sha('p41'),b['files']['p41'])
    def test_slot_map(self):
        d=Device(None)
        hw='aarch64 30547968 mediatek,mt6890 telstra,meteor2'
        parts='layout rom'
        for a,slot,root,state in [(True,'a','28',USED),(False,'b','41',ORIG)]:
            cmd='root=/dev/mmcblk0p'+root+' bootslot='+slot
            for capacity in ('30547968','20365312'):
                d.run=Mock(side_effect=[hw.replace('30547968',capacity),cmd,parts,state])
                self.assertEqual(d.guard(a),state)
                probe=d.run.call_args_list[2].args[0]
                self.assertIn('/sys/class/block/mmcblk0p'+root+'/dev',probe)
                self.assertIn('/sys/class/block/mmcblk0p*/uevent',probe)
            for wrong in [[hw.replace('mt6890','mt7986')], [hw,cmd+' bootslot=b'],
                          [hw,cmd+' root=/dev/mmcblk0p28'], [hw,cmd,parts[:-4]],
                          [hw.replace('aarch64','arm')], [hw.replace('meteor2','meteor')],
                          [hw,cmd,'rom'], [hw,cmd,parts,'unknown']]:
                d.run=Mock(side_effect=wrong)
                self.assertRaises(Stop,d.guard,a)
                self.assertFalse(any('of=' in c.args[0] for c in d.run.call_args_list))
        self.assertRaises(Stop,d.sha,'p41;echo')
    def test_recovery_hash(self):
        d=Mock()
        d.sha.return_value='a'
        save(self.p/'backup.json',{'files':{'p39':'a','p40':'a'}})
        for bad in ['', 'different']:
            d.run.return_value=bad
            self.assertRaises(Stop,bound,d,self.p,True)
            self.assertEqual(d.run.call_args.args[0],'head -c 107885248 /dev/mmcblk0p41 | sha256sum')
        d.run.return_value=STOCK+'  -'
        bound(d,self.p,True)
        d.sha.return_value='different'
        self.assertRaises(Stop,bound,d,self.p,True)
    def test_no_unsafe_transition(self):
        d=Mock()
        for before,new in [(ORIG,ACTIVE),(FALL,ACTIVE),(ACTIVE,TRIAL),(USED,TRIAL)]:
            d.misc.return_value=before
            self.assertRaises(Stop,switch,d,before,new)
        d.run.assert_not_called()
    def test_unavailable_tools(self):
        d=Mock()
        d.guard.return_value=ORIG
        d.run.return_value='unavailable'
        self.assertRaises(Stop,deploy,d,self.p,True,noop,self.event,'0'*64)
        self.assertEqual(d.run.call_count,1)
        self.assertIn('blockdev',d.run.call_args.args[0])
        self.assertIn('tmpfs',d.run.call_args.args[0])
        self.assertRaises(Stop,deploy,d,self.p,'False',noop,self.event)
    def test_busy_slot(self):
        d=Mock()
        d.guard.return_value=ORIG
        d.run.side_effect=['ready','busy']
        self.assertRaises(Stop,deploy,d,self.p,False,noop,self.event)
        self.assertEqual(d.run.call_count,2)
        self.assertIn('/proc/self/mountinfo',d.run.call_args.args[0])
        self.assertNotIn('of=',d.run.call_args.args[0])
    def test_health(self):
        d=Device(None)
        d.guard=Mock(return_value=USED)
        for release,web in [('6.12.122',''),('4.19.190','ready')]:
            d.run=Mock(side_effect=['',release,web])
            self.assertRaises(Stop,d.health)
        d.run=Mock(side_effect=['','6.12.122','ready'])
        self.assertEqual(d.health(),USED)
    def test_return_without_healthy_radio(self):
        d=Mock()
        d.guard.return_value=USED
        d.misc.side_effect=[USED,ORIG]
        d.run.return_value='ready'
        with patch('engine.bound'):
            finish(d,self.p,True)
        d.health.assert_not_called()
        self.assertIn('seek=2056',d.run.call_args_list[-2].args[0])
        self.assertIn('reboot',d.run.call_args.args[0])
    def test_link(self):
        real=self.p/'data'
        real.write_text('{}')
        alias=self.p/'backup.json'
        try:alias.symlink_to(real)
        except OSError:self.skipTest('symbolic links unavailable')
        self.assertRaises(Stop,meta,alias)
    def test_auth_key(self):
        key=Ed25519PrivateKey.generate()
        p=self.p/'key'
        p.write_bytes(key.private_bytes(ser.Encoding.PEM,ser.PrivateFormat.OpenSSH,ser.NoEncryption()))
        self.assertTrue(fingerprint(paramiko.Ed25519Key.from_private_key_file(str(p))).startswith('SHA256:'))
if __name__=='__main__':
    _application.setStyleSheet(STYLE);unittest.main()
