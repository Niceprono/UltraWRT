# SPDX-License-Identifier: GPL-2.0-only
import os, socket, subprocess, json, time, hashlib, base64, ipaddress, re, gzip, shutil, uuid, tempfile, threading, select, socketserver
from pathlib import Path
from contextlib import contextmanager
import paramiko
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization as ser
RES=Path(__file__).resolve().parent/'resources'
import sys
if sys.platform=='darwin':
    os.umask(0o077)
    os.environ["PATH"]="/usr/bin:/bin:/usr/sbin:/sbin:/Applications/Docker.app/Contents/Resources/bin:/opt/homebrew/bin:/usr/local/bin"
    os.environ["QT_QPA_PLATFORM"]="cocoa"
    os.environ["QT_PLUGIN_PATH"]=str(Path(paramiko.__file__).resolve().parents[1]/"PySide6/Qt/plugins")

Mi=1024**2
STOCK='9217b24db94b9404496f3ec4a2a18ee7263082835932e54a35d64860e0a41d28'
HEADER='0041423000000000'
ORIG=HEADER+'0e0201010f020101'
FALL=HEADER+'000000000f020101'
TRIAL=HEADER+'0f0100000e020101'
USED=HEADER+'0f0000000e020101'
ACTIVE=HEADER+'0f0201010e020101'
class Stop(Exception): pass
def check(ok,msg):
    if not ok: raise Stop(msg)
def local(args,timeout=30):
    p=subprocess.run(args,capture_output=True,timeout=timeout)
    return p.returncode,p.stdout.decode('utf8','replace').strip()
def adapters():
    rc,raw=local(['/usr/sbin/networksetup','-listallhardwareports'])
    check(rc==0,'Réseau indisponible|Network unavailable')
    result=[]
    for name,device in re.findall(r'Hardware Port:\s*([^\n]+)\nDevice:\s*(en\d+)\s*\n',raw):
        if re.search(r'wi[- ]?fi|airport|bluetooth|iphone|ipad|bridge|wireless|802\.11',name,re.I):continue
        code,status=local(['/sbin/ifconfig',device])
        if not code and 'status: active' in status and 'ether ' in status:
            try: idx=socket.if_nametoindex(device)
            except OSError:continue
            result.append({'id':idx,'name':name+' · '+device})
    return result
def discover(idx):
    name=socket.if_indextoname(int(idx))
    check(re.fullmatch(r'en\d+',name),'Interface incorrecte|Invalid interface')
    try:local(['/sbin/ping6','-c','2','-i','1','ff02::1%'+name],5)
    except (OSError,subprocess.TimeoutExpired):pass
    rc,raw=local(['/usr/sbin/ndp','-an'])
    check(not rc,'Lecture IPv6 impossible|IPv6 lookup failed')
    neighbors=set()
    for line in raw.splitlines():
        parts=line.split()
        if len(parts)<4 or parts[2]!=name or 'permanent' in line or 'incomplete' in line:continue
        ip=parts[0].split('%')[0]
        try:
            if ipaddress.IPv6Address(ip).is_link_local:neighbors.add(ip)
        except ValueError:continue
    return sorted(neighbors)
def fingerprint(key):
    return 'SHA256:'+base64.b64encode(hashlib.sha256(key.asbytes()).digest()).decode().rstrip('=')
def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def meta(p):
    return json.loads(p.read_text(encoding='utf8'))
def save(p,obj):
    with p.open('x',encoding='utf8') as f:json.dump(obj,f,indent=2)
def ssh(ip,idx,a=False):
    try: addr=ipaddress.IPv6Address(ip.strip().split('%')[0])
    except ValueError:raise Stop('Adresse IPv6 incorrecte|Invalid IPv6 address')
    check(addr.is_link_local and int(idx) in [int(i['id']) for i in adapters()],'Vérifiez Ethernet et IPv6 locale.|Check Ethernet and link-local IPv6.')
    s=socket.socket(socket.AF_INET6)
    s.settimeout(10)
    try:
        s.connect((str(addr),22,0,int(idx)))
        t=paramiko.Transport(s)
        t.get_security_options().key_types=('ssh-ed25519',) if a else ('ecdsa-sha2-nistp256',)
        t.start_client(timeout=12)
        t.set_keepalive(20)
        return t
    except Exception:
        s.close()
        raise
class Device:
    def __init__(self,t): self.t=t
    def run(self,cmd,f=None,upload=None):
        with self.t.open_session(timeout=15) as c:
            c.settimeout(360)
            c.set_combine_stderr(False)
            c.exec_command(cmd)
            if upload:
                with upload.open('rb') as src:
                    while b:=src.read(131072): c.sendall(b)
            c.shutdown_write()
            data=bytearray()
            while b:=c.recv(131072):
                if f:f.write(b)
                else:data.extend(b)
                check(len(data)<Mi,'SSH • réponse trop longue|SSH • response too large')
            check(c.recv_exit_status()==0,'Commande refusée par le modem. Contrôlez son état.|Device command failed. Check device state.')
            return bytes(data).decode('utf8','replace').strip()
    def misc(self):
        return self.run("""dd if=/dev/mmcblk0p1 bs=1 skip=2048 count=16 2>/dev/null | hexdump -v -e '1/1 "%02x"'""")
    def guard(self,a=False):
        hw=self.run(r"""uname -m; cat /sys/class/block/mmcblk0/size; tr '\000' '\n' </proc/device-tree/compatible | grep -x telstra,meteor2""")
        check(hw.split()==['aarch64','30547968','telstra,meteor2'],'Modèle incompatible|Unsupported model')
        cmd=self.run('cat /proc/cmdline').split()
        check(('bootslot=a' if a else 'bootslot=b') in cmd and ('root=/dev/mmcblk0p28' if a else 'root=/dev/mmcblk0p41') in cmd,'Mauvais emplacement de démarrage|Unexpected boot slot')
        lines=self.run('for p in 1 26 28 39 40 41; do d=/sys/class/block/mmcblk0p$p; sed -n s/^PARTNAME=//p $d/uevent; cat $d/size; done').split()
        check(lines=='misc 1024 boot_a 65536 rootfs_a 524288 boot_b 65536 rootfs_sig_b 1024 rootfs_b 524288'.split(),'Partitions incompatibles|Unexpected partition map')
        state=self.misc()
        check(state in ((TRIAL,USED,ACTIVE) if a else (ORIG,FALL)),'État A/B inattendu|Unexpected A/B state')
        return state
    def sha(self,n):
        return self.run('sha256sum /dev/mmcblk0'+n).split()[0]
    def health(self):
        state=self.guard(True)
        self.run('test -f /tmp/bootguard.ok && test -f /tmp/telstra/OK && test "$(cat /proc/sys/kernel/tainted)" = 0 && test "$(cat /sys/class/block/mmcblk0p39/ro /sys/class/block/mmcblk0p40/ro /sys/class/block/mmcblk0p41/ro | tr -d \'\\n\')" = 111 && test "$(iw list | grep -c "^Wiphy")" -ge 2 && test "$(ls -d /sys/class/thermal/thermal_zone* | wc -l)" -ge 17 && telstra-at AT+CGMR | grep -q OK')
        check(self.run('uname -r').startswith('6.12.'),'Noyau inattendu|Unexpected kernel')
        return state
def backup(d,folder,pin,log,cancel):
    d.guard()
    check(shutil.disk_usage(folder).free>18*1024**3,'18 Gio libres requis|18 GiB free required')
    check(not (folder/'backup.json').exists(),'Choisir un dossier neuf|Choose a new folder')
    info={'pin':pin,'files':{}}
    for i in range(1,56):
        check(not cancel.is_set(),'Sauvegarde interrompue|Backup cancelled')
        n='p'+str(i) if i<=51 else ('boot0','boot1','gpt-start','gpt-end')[i-52]
        log(n,int(i*99/55))
        if i<=53:
            cmd='cat /dev/mmcblk0'+n
            size=int(d.run('cat /sys/class/block/mmcblk0'+n+'/size'))*512
        else:
            size=(34 if i==54 else 33)*512
            cmd='dd if=/dev/mmcblk0 bs=512 '+('count=34' if i==54 else 'skip=30547935 count=33')+' 2>/dev/null'
        p=folder/(n+'.img')
        with p.open('xb') as f:d.run(cmd,f=f)
        check(size>0 and p.stat().st_size==size,'Taille incorrecte|Size mismatch')
        h=digest(p)
        remote=d.sha(n) if i<=53 else d.run(cmd+' | sha256sum').split()[0]
        check(h==remote,'Copie différente, reprendre dans un dossier neuf|Backup mismatch, retry in a fresh folder')
        info['files'][n]=h
    d.guard()
    save(folder/'backup.json',info)
def verify(folder,log,cancel):
    b=meta(folder/'backup.json')
    for i,n in enumerate(['p'+str(j) for j in range(1,52)]+['boot0','boot1','gpt-start','gpt-end']):
        check(not cancel.is_set(),'Annulé|Cancelled')
        log(n,i*100//55)
        check(digest(folder/(n+'.img'))==b['files'][n],'Copie altérée|Backup altered')
    return b
def images(folder):
    m=meta(folder/'images.json')
    for f,size,sig in [('boot-A.img',32,b'ANDROID!'),('racine-A.img',256,b'hsqs')]:
        p=folder/f
        with p.open('rb') as src:header=src.read(len(sig))
        check(header==sig and p.stat().st_size==size*Mi and digest(p)==m[f],'Image incorrecte|Invalid image')
    check(m['backup']==digest(folder/'backup.json') and m['host']==digest(folder/'hote-a.known_hosts'),'Dossier incohérent|Mismatched folder')
    return m


def details(d):
    lines=d.run(r"""cat /proc/cmdline; uname -r; cat /etc/openwrt_release 2>/dev/null; cat /etc/telstra-build 2>/dev/null || true""").splitlines()
    slot=re.search(r'bootslot=([ab])\b',lines[0])
    def release(k):
        return next((l.split('=',1)[1].strip("'\"") for l in lines if l.startswith(k+'=')),'—')
    radio=d.run('if command -v telstra-at >/dev/null; then telstra-at AT+CGMR 2>/dev/null | head -c 500; fi')
    radio=' '.join(l for l in radio.splitlines() if l.strip() not in ('OK','AT+CGMR','ERROR'))
    return [slot[1].upper() if slot else '?',release('DISTRIB_DESCRIPTION'),release('DISTRIB_REVISION'),lines[1],radio[:100] or '—',d.misc()]
def auth(folder,ip,idx,a,pw,expected):
    t=ssh(ip,idx,a)
    try:
        key=t.get_remote_server_key()
        if a:
            known=(folder/'hote-a.known_hosts').read_text().split()
            check(known[:3]==['ultrawrt-a',key.get_name(),key.get_base64()],'Clé A différente|A host key mismatch')
            t.auth_publickey('root',paramiko.Ed25519Key.from_private_key_file(str(folder/'admin_ed25519')))
        else:
            check(expected==fingerprint(key),'Comparer et confirmer la clé SSH|Check and confirm the host key')
            t.auth_password('root',pw,fallback=False)
        return t
    except Exception:
        t.close()
        raise
def prerequisites():
    missing=[x for x in ('docker','git','curl','openssl','shasum','bash') if not shutil.which(x)]
    check(not missing,'Outils absents • '+', '.join(missing)+'|Missing tools • '+', '.join(missing))
    rc,_=local(['/usr/bin/xcode-select','-p'])
    check(not rc,'Outils en ligne de commande Apple requis|Apple Command Line Tools required')
    rc,_=local(['docker','info'],45)
    check(rc==0,'Démarrez Docker Desktop|Start Docker Desktop')
def build(folder,sdk,log,cancel):
    prerequisites()
    check(not (folder/'images.json').exists(),'Images déjà créées|Images already built')
    verify(folder,log,cancel)
    with (folder/'p41.img').open('rb') as f:
        check(hashlib.sha256(f.read(107885248)).hexdigest()==STOCK,'Version B différente du modèle testé|Stock firmware differs from reference')
    for n in ['root_pubk.pem','img_pubk.pem','img_prvk.pem']:
        check((sdk/n).is_file(),'Clés SDK manquantes|Missing SDK keys')
    priv=folder/'admin_ed25519'
    if not priv.exists():
        k=Ed25519PrivateKey.generate()
        with priv.open('xb') as f:f.write(k.private_bytes(ser.Encoding.PEM,ser.PrivateFormat.OpenSSH,ser.NoEncryption()))
    key=paramiko.Ed25519Key.from_private_key_file(str(priv))
    (folder/'admin_ed25519.pub').write_text('ssh-ed25519 '+key.get_base64()+'\n',encoding='ascii')
    args=['/bin/bash',str(RES/'build.sh'),str(folder.resolve()),str(sdk.resolve()),str(RES)]
    log('Docker',0)
    with subprocess.Popen(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT) as p:
        last='Docker'
        for line in p.stdout:
            if line.startswith(b'UW:'):
                last=line.decode().strip()[3:]
                log(last,-1)
        check(p.wait()==0,'Échec de construction • '+last+'|Build failed • '+last)
    files=['boot-A.img','racine-A.img']
    for f in files:
        check(digest(folder/f)==(folder/(f+'.sha256')).read_text().split()[0],'Erreur de transfert|Transfer error')
    m={f:digest(folder/f) for f in files}
    m.update(backup=digest(folder/'backup.json'),host=digest(folder/'hote-a.known_hosts'))
    save(folder/'images.json',m)
    images(folder)
def bound(d,folder,a):
    b=meta(folder/'backup.json')
    if not a:check(fingerprint(d.t.get_remote_server_key())==b['pin'],'Autre modem|Device mismatch')
    for n in ('p39','p40'):
        check(d.sha(n)==b['files'][n],'B a changé|B changed')
    return b
def switch(d,before,new):
    check(d.misc()==before and new in (TRIAL,ORIG,ACTIVE),'État modifié|State changed')
    payload=''.join('\\%03o'%x for x in bytes.fromhex(new[16:]))
    d.run("""set -e
p=/dev/mmcblk0p1
f=$(mktemp /tmp/uw.XXXXXX)
trap 'rm -f "$f"; blockdev --setro "$p" || true' EXIT
printf '%s' > "$f"
test "$(hexdump -v -e '1/1 "%%02x"' "$f")" = %s
blockdev --setrw "$p"
dd if="$f" of="$p" bs=1 seek=2056 count=8 conv=notrunc,fsync
sync
blockdev --setro "$p" """%(payload,new[16:]))
    check(d.misc()==new,'État non confirmé, ne pas redémarrer|State unconfirmed, do not reboot')
def deploy(d,folder,write,log,cancel):
    b=verify(folder,log,cancel)
    m=images(folder)
    state=d.guard()
    bound(d,folder,False)
    with (folder/'p41.img').open('rb') as f:
        check(hashlib.sha256(f.read(107885248)).hexdigest()==STOCK,'Version B différente|B version mismatch')
    check(b['files']['p26']==b['files']['p39'],'A diffère du système B|A differs from stock B')
    for n,f in [('26','boot-A.img'),('28','racine-A.img')]:
        check(d.sha('p'+n) in (b['files']['p'+n],m[f]),'A a changé|Slot A changed')
    for n,f in [('26','boot-A.img'),('28','racine-A.img')]:
        log(f,30 if n=='26' else 65)
        with tempfile.TemporaryDirectory(dir=folder) as td:
            gz=Path(td)/'image.gz'
            with (folder/f).open('rb') as src,gzip.open(gz,'wb',compresslevel=1) as dest:shutil.copyfileobj(src,dest)
            ram=int(d.run("awk '/^MemAvailable:/{print $2}' /proc/meminfo"))*1024
            free=int(d.run("df -k /tmp | tail -1 | awk '{print $4}'"))*1024
            check(min(ram,free)>gz.stat().st_size+64*Mi,'RAM insuffisante|Insufficient RAM')
            path='/tmp/uw-'+uuid.uuid4().hex
            try:
                d.run('umask 077; cat > '+path,upload=gz)
                check(d.run('zcat '+path+' | sha256sum').split()[0]==m[f],'Transfert altéré|Transfer mismatch')
                if write:
                    check(d.guard()==state,'État modifié|State changed')
                    d.run("""set -e
p=/dev/mmcblk0p%s
trap 'blockdev --setro "$p" || true' EXIT
blockdev --setrw "$p"
zcat %s | dd of="$p" bs=1M conv=fsync
sync
blockdev --setro "$p"
echo 3 > /proc/sys/vm/drop_caches"""%(n,path))
                    check(d.sha('p'+n)==m[f],'Relecture incorrecte|Read-back failed')
                    bound(d,folder,False)
            finally:d.run('rm -f '+path)
    if write:
        check(d.guard()==state and d.sha('p26')==m['boot-A.img'] and d.sha('p28')==m['racine-A.img'],'Échec de vérification|Verification failed')
        switch(d,state,TRIAL)
        d.run('sync; (sleep 3; reboot) >/dev/null 2>&1 </dev/null &')
def finish(d,folder,back):
    state=d.guard(True) if back else d.health()
    bound(d,folder,True)
    if not back:check(state in (TRIAL,USED),'Essai A requis|Trial A required')
    switch(d,state,ORIG if back else ACTIVE)
    if back:d.run('sync; (sleep 3; reboot) >/dev/null 2>&1 </dev/null &')
class Tunnel(socketserver.ThreadingTCPServer):
    daemon_threads=True
    def __init__(self,t):
        class Forward(socketserver.BaseRequestHandler):
            def handle(self):
                with t.open_channel('direct-tcpip',('127.0.0.1',80),self.client_address,timeout=10) as c:
                    while True:
                        for s in select.select([c,self.request],[],[],60)[0]:
                            data=s.recv(32768)
                            if not data:return
                            (self.request if s is c else c).sendall(data)
        super().__init__(('127.0.0.1',0),Forward)
        self.t=t
        threading.Thread(target=self.serve_forever,daemon=True).start()
    def close(self):
        self.shutdown()
        self.server_close()
        self.t.close()
