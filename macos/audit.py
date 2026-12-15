from pathlib import Path
from macho import *
import hashlib,plistlib
for name in glob.glob('dist/UltraWRT-macOS-*.zip'):
 z=zipfile.ZipFile(name)
 target='arm64' if 'Apple' in name else 'x86_64'
 count=0
 for n in z.namelist():
  b=z.read(n)
  if not b.startswith((b'\xca\xfe\xba\xbe',b'\xcf\xfa\xed\xfe')):continue
  if b[:4]==b'\xca\xfe\xba\xbe':
   for i in range(struct.unpack_from('>I',b,4)[0]):
    cpu,_,at,len_,_=struct.unpack_from('>IIIII',b,8+i*20)
    if (cpu==0x100000c)==(target=='arm64'):
     b=b[at:at+len_];break
  cs=dict(segments(b))[target]
  assert z.getinfo(n).external_attr>>16&0o111
  count+=1
  for k,v in cs:
   if k==12 and v.startswith('@rpath/'):
    import posixpath as pp
    rr=[x.replace('@loader_path',pp.dirname(n)) for j,x in cs if j==0x8000001c]
    if not any(pp.normpath(pp.join(r,v[7:])) in z.namelist() for r in rr):print('check RPATH',n,v,rr)
  if target!='arm64':continue
  p=dict(cs)[29]
  assert struct.unpack_from('>I',b,p)[0]==0xfade0cc0
  cd=p+struct.unpack_from('>I',b,p+16)[0]
  assert struct.unpack_from('>I',b,cd)[0]==0xfade0c02
  h,_,_,pages,lim,size,typ,_,exp=struct.unpack_from('>5I4B',b,cd+16)
  for i in range(pages):
   data=b[i<<exp:min((i+1)<<exp,lim)]
   if hashlib.new({1:'sha1',2:'sha256',3:'sha256',4:'sha384'}[typ],data).digest()[:size]!=b[cd+h+size*i:cd+h+size*(i+1)]:raise ValueError(n)
 print(target,count,'checked')
