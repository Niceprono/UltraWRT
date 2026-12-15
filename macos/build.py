"""Cross-build both macOS archives, or build locally with --native-arm64."""
from pathlib import Path
import argparse, platform
import os,hashlib,subprocess as sp,sys
parser = argparse.ArgumentParser(description=__doc__)
targets = parser.add_mutually_exclusive_group()
targets.add_argument('--native-arm64', action='store_true')
targets.add_argument('--apple-clang', action='store_true', help='Build both launchers on Apple Silicon')
args = parser.parse_args()
native = args.native_arm64 or args.apple_clang
if native and (sys.platform != 'darwin' or platform.machine() != 'arm64'):
    parser.error('Apple Clang mode requires native Apple Silicon Python')
def run(*args):sp.run(args,check=True)
def check(path,h):
    if hashlib.sha256(path.read_bytes()).hexdigest()!=h:raise ValueError(path)
os.chdir(Path(__file__).resolve().parent)
os.environ['PYTHONPATH']=str(Path('tools').resolve())
os.environ['ZIG_GLOBAL_CACHE_DIR']=str(Path('cache').resolve())
os.environ['ZIG_LOCAL_CACHE_DIR']=str(Path('cache-local').resolve())
zig=Path('tools/ziglang')/('zig.exe' if os.name=='nt' else 'zig')
curl='curl.exe' if os.name=='nt' else 'curl'
if native:
    from PIL import Image
elif not zig.exists():
    run(sys.executable,'-m','pip','install','--target','tools','ziglang==0.14.1','pillow==13.0.0')
for key,h in [('aarch64','20f92cc152f5aa46ea47acace237833feb7c1b2a538e7845cca186aa69f99041'),('x86_64','55b6910ea46be6277d7076bae8a837f941907af146cba5327076a6d3e22d63ae')]:
    arch='arm64' if key=='aarch64' else key
    if args.native_arm64 and arch != 'arm64': continue
    p=Path(arch+'.tgz')
    if not p.exists():run(curl,'-fsSL','--retry','3','https://github.com/astral-sh/python-build-standalone/releases/download/20261211/cpython-3.13.18%2B20261211-'+key+'-apple-darwin-install_only_stripped.tar.gz','-o',p)
    check(p,h)
    if native:
        run('/usr/bin/clang','-arch',arch,'-mmacosx-version-min=14.0','-Os','src/launcher.c','-o','launcher-'+key)
    else:
        run(str(zig),'cc','-target',key+'-macos.14.0','-Os','-s','src/launcher.c','-o','launcher-'+key)
for line in Path('wheels.sha256').read_text().splitlines():
    h,n=line.split('  ')
    p=Path(n)
    if args.native_arm64 and p.parts[0]=='x86_64': continue
    p.parent.mkdir(exist_ok=True)
    if not p.exists():
        import json,urllib.request
        package,version=p.name.split('-')[:2]
        with urllib.request.urlopen('https://pypi.org/pypi/'+package+'/'+version+'/json') as r:
            url=next(o['url'] for o in json.load(r)['urls'] if o['filename']==p.name and o['digests']['sha256']==h)
        run(curl,'-fsSL','--retry','3',url,'-o',p)
    check(p,h)
Path('dist').mkdir(exist_ok=True)
run(sys.executable,'package.py',*sys.argv[1:])
run(sys.executable,'audit.py')
