import plistlib,tarfile,zipfile,re,struct,hashlib,sys,glob,os
from pathlib import Path
from macho import segments
from PIL import Image,ImageDraw
icon=Image.new('RGBA',(1024,1024))
d=ImageDraw.Draw(icon)
d.rounded_rectangle((64,64,960,960),radius=201,fill='#0b2831')
for i,h in enumerate([250,390,550]):
    d.rounded_rectangle((244+196*i,787-h,383+196*i,787),radius=68,fill=('#68ebc3','#52d2bf','#2eb4b1')[i])
icon.save('UltraWRT.icns')
base='UltraWRT.app/Contents/'
res='Resources/'
py=res+'python/'
site=py+'lib/python3.13/site-packages/'
def pack(arch):
    key='aarch64' if arch=='arm64' else arch
    label='Apple-Silicon' if arch=='arm64' else 'Intel'
    name=Path('dist')/('UltraWRT-macOS-'+label+'.zip')
    binaries={}
    selected=list(Path('qt').glob('*.whl'))+list(Path('x86_64').glob('*.whl' if arch=='x86_64' else 'none'))+[n for n in Path('arm64').glob('*.whl') if not n.name.startswith(('shiboken','pyside')) and (arch=='arm64' or 'universal2' in n.name or 'none-any' in n.name)]
    assert len(selected)==9,selected
    with zipfile.ZipFile(name,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=5) as out:
        def add(n,data,x=False):
            assert '..' not in n.split('/') and not n.startswith('/')
            info=zipfile.ZipInfo(base+n,(2026,12,15,12,0,0))
            info.create_system=3
            if data[:4] in [b'\xcf\xfa\xed\xfe',b'\xca\xfe\xba\xbe']:
                cs=dict(segments(data))[arch]
                binaries[n]=cs
                if arch=='arm64' and not any(k==29 for k,v in cs): print('missing signature',n)
                x=True
            info.external_attr=(0o100755 if x else 0o100644)<<16
            out.writestr(info,data,compress_type=zipfile.ZIP_DEFLATED,compresslevel=5)
        add('MacOS/UltraWRT',Path('launcher-'+key).read_bytes(),True)
        add(res+'UltraWRT.icns',Path('UltraWRT.icns').read_bytes())
        add('Info.plist',plistlib.dumps(dict(CFBundleName='UltraWRT',CFBundleDisplayName='UltraWRT',CFBundleExecutable='UltraWRT',CFBundleIdentifier='io.github.niceprono.ultrawrt',CFBundlePackageType='APPL',CFBundleInfoDictionaryVersion='6.0',CFBundleShortVersionString='0.1.0',CFBundleVersion='6',CFBundleIconFile='UltraWRT.icns',NSHighResolutionCapable=True,NSLocalNetworkUsageDescription='UltraWRT uses local Ethernet to find your AW1000 and connect via SSH.',LSMinimumSystemVersion='14.0',CFBundleDevelopmentRegion='en',CFBundleLocalizations=['en','fr'])))
        for lang,txt in [('fr','UltraWRT utilise le réseau Ethernet local pour détecter votre AW1000 et établir la connexion SSH.'),('en','UltraWRT uses local Ethernet to find your AW1000 and connect via SSH.')]:
            add(res+lang+'.lproj/InfoPlist.strings',('\"NSLocalNetworkUsageDescription\" = \"'+txt+'\";\n').encode('utf-16'))
        for helper in ('__init__.py','alpha3.py','assistant_ui.py','core_engine.py','github_update.py','window.py'):
            add(res+'desktop/desktop/'+helper,(Path('../desktop')/helper).read_bytes())
        for relative in ('main.py','engine.py','resources/build.sh'):
            path=Path('src')/relative
            add(res+'desktop/'+relative,path.read_bytes(),path.suffix=='.sh')
        for line in Path('shared.txt').read_text().splitlines():
            target,original=line.split(' ',1)
            add(res+'desktop/'+target[4:],(Path('..')/original).read_bytes(),target.endswith('.sh'))
        with tarfile.open(arch+'.tgz') as t:
            for m in t:
                n=m.name
                if not m.isfile():continue
                if n.startswith(('python/lib/python3.13/','python/licenses/')) or n in ('python/bin/python3.13','python/lib/libpython3.13.dylib'):
                    if any(v in n for v in ['__pycache__','/site-packages/','/idlelib/','/tkinter/','/_tkinter.','/ensurepip/','/config-3.13','/test/']):continue
                    if n=='python/bin/python3.13':n='python/bin/python3'
                    add(res+n,t.extractfile(m).read(),bool(m.mode & 0o111))
        for path in selected:
            with zipfile.ZipFile(path) as z:
                for n in z.namelist():
                    if n.endswith('/') or n.endswith('.pyc'):continue
                    if n.startswith('PySide6/') and not re.search(r'^PySide6/(?:[^/]+\.py$|Qt(?:Gui|Widgets|Core)\.abi3\.so$|libpyside6\.abi3.*dylib$|Qt/lib/Qt(?:Core|Widgets|Gui|DBus)\.framework/|Qt/plugins/(?:platforms/libqcocoa|styles/libqmacstyle|imageformats/libqico)\.dylib$|support/)',n):continue
                    add(site+n,z.read(n))
        add(res+'wheels.sha256',''.join(hashlib.sha256(f.read_bytes()).hexdigest()+'  '+f.name+'\n' for f in selected).encode())
        names=set(out.namelist())
        for n,cmds in binaries.items():
            for k,v in cmds:
                if k==12 and v.startswith('@rpath/'):
                    if not any(q.endswith('/'+v[7:]) for q in names):print('unresolved',n,v)
                if k==12 and not v.startswith(('@','/usr/lib','/System/')): print('non-system dependency',n,v)
                if k==50 and v>14:print('requires newer macOS',n,v)
        print(arch,len(names),len(binaries),list(x for x in names if x.endswith('libqcocoa.dylib')),flush=True)
    with zipfile.ZipFile(name) as z:
        assert not z.testzip()
        assert (z.getinfo(base+'MacOS/UltraWRT').external_attr>>16)&0o111
        assert len(z.namelist())==len(set(z.namelist()))
        for n in ['PySide6/QtWidgets.abi3.so','PySide6/Qt/plugins/platforms/libqcocoa.dylib','paramiko/__init__.py','cryptography/__init__.py','nacl/__init__.py','bcrypt/__init__.py','shiboken6/__init__.py']:
            assert base+site+n in z.namelist()
    print(name.name,name.stat().st_size,hashlib.sha256(name.read_bytes()).hexdigest(),flush=True)
pack('arm64')
if '--native-arm64' not in sys.argv[1:]:
    pack('x86_64')
