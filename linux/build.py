# SPDX-License-Identifier: GPL-2.0-only
"""Assemble a type 2 x86-64 AppImage from pinned upstream distributions."""
import os,sys,io,tarfile,zipfile,re,struct,hashlib,urllib.request,json,subprocess as sp,shutil,tempfile,zlib
from pathlib import Path
here=Path(__file__).resolve().parent
root=here.parent
def obtain(file,url,sha):
    if not file.exists():
        with urllib.request.urlopen(url) as resp,file.open('xb') as dest:shutil.copyfileobj(resp,dest)
    if hashlib.sha256(file.read_bytes()).hexdigest()!=sha:raise ValueError(file)
def icon():
    def chunk(k,v):return struct.pack('>I',len(v))+k+v+struct.pack('>I',zlib.crc32(k+v))
    def inside(x,y,w,h,r):
        return (x-min(max(x,r),w-r))**2+(y-min(max(y,r),h-r))**2<=r*r
    def color(x,y):
        for i,h in enumerate([70,110,156]):
            if inside(x-52-i*56,y-202+h,38,h,18):return bytes.fromhex(['68ebc3ff','52d2bfff','2eb4b1ff'][i])
        return bytes.fromhex('0b2831ff') if inside(x,y,255,255,60) else bytes(4)
    data=b''.join(b'\0'+b''.join(color(x,y) for x in range(256)) for y in range(256))
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',256,256,8,6,0,0,0))+chunk(b'IDAT',zlib.compress(data))+chunk(b'IEND',b'')
def assemble(work):
    p=work/'python.tgz'
    runtime=work/'runtime'
    obtain(p,'https://github.com/astral-sh/python-build-standalone/releases/download/20261211/cpython-3.13.18%2B20261211-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz','611aa9224aa2888f72cb561e68938a16fd6fdfef92a2bbdaee439adf54b61dca')
    obtain(runtime,'https://github.com/AppImage/type2-runtime/releases/download/continuous/runtime-x86_64','617aa77314d57c8b8e4fae9c3f0b35af7b30d5529cb69e98f64f92510ed98a46')
    if runtime.read_bytes()[8:11]!=b'AI\x02':raise ValueError('AppImage runtime')
    wheels=work/'wheels';wheels.mkdir(exist_ok=True)
    paths=[]
    for l in (here/'wheels.sha256').read_text().splitlines():
        sha,name=l.split('  ')
        path=wheels/name
        url=None
        if not path.exists():
            lib,v=name.split('-')[:2]
            with urllib.request.urlopen('https://pypi.org/pypi/'+lib+'/'+v+'/json') as resp:
                url=next(it['url'] for it in json.load(resp)['urls'] if it['filename']==name)
        obtain(path,url,sha);paths.append(path)
    with tarfile.open(work/'app.tar','w',format=tarfile.GNU_FORMAT) as tar:
        def add(name,b,execute=False):
            if name.startswith('/') or '..' in name.split('/'):raise ValueError(name)
            t=tarfile.TarInfo(name);t.mode=0o755 if execute or b[:4]==b'\x7fELF' else 0o644
            t.size=len(b);tar.addfile(t,io.BytesIO(b))
        for f in ('AppRun','ultrawrt.desktop'):add(f,(here/f).read_bytes(),f=='AppRun')
        pic=icon();add('ultrawrt.png',pic);add('.DirIcon',pic)
        for helper in ('__init__.py','alpha3.py','assistant_ui.py','core_engine.py','github_update.py','window.py'):
            add('usr/desktop/desktop/'+helper,(root/'desktop'/helper).read_bytes())
        for f in ('main.py','engine.py','resources/build.sh'):add('usr/desktop/'+f,(here/'src'/f).read_bytes(),f.endswith('.sh'))
        for n in (here/'resources.txt').read_text().splitlines():add('usr/desktop/resources/'+n,(root/n).read_bytes(),n.endswith('.sh'))
        for n in ['LICENSE','NOTICE.md']:add('usr/share/doc/ultrawrt/'+n,(root/n).read_bytes())
        with tarfile.open(p) as t:
            for m in t:
                n=m.name
                if not m.isfile():continue
                if n.startswith('python/lib/python3.13/') or n in ('python/bin/python3.13','python/lib/libpython3.13.so.1.0','python/lib/libncursesw.so.6'):
                    if any(v in n for v in ['__pycache__','/site-packages/','/idlelib/','/tkinter/','/_tkinter.','/ensurepip/','/config-3.13','/test/']):continue
                    if n=='python/bin/python3.13':n='python/bin/python3'
                    add('usr/'+n[7:],t.extractfile(m).read(),bool(m.mode & 0o111))
        for f in paths:
            with zipfile.ZipFile(f) as z:
                for n in z.namelist():
                    if n.endswith('/') or n.endswith('.pyc'):continue
                    if n.startswith('PySide6/') and not re.search(r'^PySide6/(?:[^/]+\.py$|Qt(?:Gui|Widgets|Core)\.abi3\.so$|libpyside6\.abi3\.so|Qt/lib/libicu|Qt/lib/libQt6(?:Core|Widgets|Gui|DBus|XcbQpa|OpenGL)\.so\.6|Qt/plugins/(?:platforms/libq(?:xcb|offscreen)|xcbglintegrations/libqxcb-[^/]+)\.so$|support/)',n):continue
                    add('usr/lib/python3.13/site-packages/'+n,z.read(n))
    with (work/'app.tar').open('rb') as inp:
        sp.run([os.environ.get('MKSQUASHFS','mksquashfs'),'-','app.sqfs','-tar','-noappend','-all-root','-no-xattrs','-no-progress','-comp','gzip','-processors','4','-mkfs-time','0'],cwd=work,stdin=inp,check=True)
    dest=work/'UltraWRT-x86_64.AppImage'
    with dest.open('wb') as f:
        for b in [runtime,work/'app.sqfs']:
            with b.open('rb') as src:shutil.copyfileobj(src,f)
    dest.chmod(0o755)
    print(dest,hashlib.sha256(dest.read_bytes()).hexdigest())
if __name__=='__main__':
    if len(sys.argv)!=2:raise SystemExit('Usage: python3 build.py OUTPUT_DIRECTORY')
    work=Path(sys.argv[1]).resolve()
    if root in work.parents or root==work:raise SystemExit('Use a separate output directory')
    work.mkdir(parents=True,exist_ok=True)
    assemble(work)
