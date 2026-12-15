import struct,glob,tarfile,zipfile
def segments(b):
 if b[:4]==b'\xca\xfe\xba\xbe':
  for i in range(struct.unpack_from('>I',b,4)[0]):
   cpu,_,offset,size,_=struct.unpack_from('>IIIII',b,8+20*i)
   yield from segments(b[offset:offset+size])
 elif b[:4]==b'\xcf\xfa\xed\xfe':
  _,cpu,_,_,nc,*_=struct.unpack_from('<8I',b)
  cmds=[]
  pos=32
  for _ in range(nc):
   c,n,d=struct.unpack_from('<3I',b,pos)
   if c in (12,0x8000001c,0x80000018,0x8000001f,13):
    cmds.append((c,b[pos+d:pos+n].split(b'\0')[0].decode()))
   if c==29:cmds.append((c,d))
   if c==50:cmds.append((c,struct.unpack_from('<I',b,pos+12)[0]>>16))
   pos+=n
  yield ('arm64' if cpu==0x100000c else 'x86_64'),cmds
if __name__=='__main__':
 def show(n,b):
  print(n,[(a,[(k,x) for k,x in cs if not str(x).startswith(('/usr/','/System/'))]) for a,cs in segments(b) if a=='arm64'])
 show('launch',open('launcher-aarch64','rb').read())
 for f in glob.glob('arm64/*.whl'):
  z=zipfile.ZipFile(f)
  for n in z.namelist():
   if n.endswith(('QtCore.abi3.so','libqcocoa.dylib','/QtGui','/QtCore','libpyside6.abi3.6.12.dylib','Shiboken.abi3.so','_rust.abi3.so')):show(n,z.read(n))
 t=tarfile.open('arm64.tgz')
 for n in t:
  if n.name.endswith(('libpython3.13.dylib','/python3.13','_ssl.cpython-313-darwin.so')) and n.isfile():show(n.name,t.extractfile(n).read())
