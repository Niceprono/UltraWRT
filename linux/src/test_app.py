import unittest, tempfile, threading, hashlib
from unittest.mock import patch,Mock
from main import *
noop=lambda *args:None
class Fake:
    def guard(self,*a):return ORIG
    def run(self,cmd,f=None):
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
    def test_valid(self):
        self.backup(Fake())
        self.assertEqual(55,len(verify(self.p,noop,self.event)['files']))
        self.assertRaises(Stop,self.backup,Fake())
        (self.p/'p4.img').write_bytes(b'oops')
        self.assertRaises(Stop,verify,self.p,noop,self.event)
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
        save(self.p/'images.json',dict(new,backup=digest(self.p/'backup.json'),host=digest(host)))
        class Router:
            def __init__(self):
                self.data=dict(b['files']);self.state=ORIG;self.writes=[];self.reboot=False
            def guard(self):return self.state
            def misc(self):return self.state
            def sha(self,n):return self.data[n]
            def run(self,cmd,upload=None):
                if upload:
                    with gzip.open(upload,'rb') as f:self.sent=hashlib.file_digest(f,'sha256').hexdigest()
                elif 'MemAvailable' in cmd or 'df -k' in cmd:return '1000000'
                elif cmd.startswith('zcat '):return self.sent
                elif 'seek=2056' in cmd:
                    assert TRIAL[16:] in cmd
                    self.state=TRIAL
                elif 'of="$p"' in cmd:
                    n=re.search('mmcblk0(p[0-9]+)',cmd)[1];self.data[n]=self.sent;self.writes.append(n)
                elif 'reboot' in cmd:self.reboot=True
                else:assert cmd.startswith('rm -f')
        d=Router()
        with patch.object(engine,'STOCK',digest(src)),patch.object(engine,'bound',return_value=b):
            deploy(d,self.p,False,noop,self.event)
            self.assertEqual((d.writes,d.state,d.reboot),([],ORIG,False))
            deploy(d,self.p,True,noop,self.event)
            self.assertEqual((d.writes,d.state,d.reboot),(['p26','p28'],TRIAL,True))
            self.assertEqual(d.sha('p41'),b['files']['p41'])
    def test_auth_key(self):
        key=Ed25519PrivateKey.generate()
        p=self.p/'key'
        p.write_bytes(key.private_bytes(ser.Encoding.PEM,ser.PrivateFormat.OpenSSH,ser.NoEncryption()))
        self.assertTrue(fingerprint(paramiko.Ed25519Key.from_private_key_file(str(p))).startswith('SHA256:'))
if __name__=='__main__':
    _application.setStyleSheet(STYLE);unittest.main()
