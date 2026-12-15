"""Console en lecture seule. L'appelant fournit le transport SSH contrôlé et l'empreinte de démarrage attendue."""
import pathlib,subprocess as sp,re,json,time,math
base=pathlib.Path(__file__).resolve().parent
def lire(rapport,session):
 lignes=rapport.decode('ascii').splitlines()
 champs='SESSION RACINE MONTAGES DISQUES NON_PROTEGES SURVEILLANCE TRANSFERT FILTRAGE TOTAL DISPONIBLE DUREE CHARGE RECEPTION EMISSION LIEN WEB'.split()
 if len(lignes)!=len(champs)+2 or lignes[0]!='ULTRAWRT_RAM_1' or lignes[-1]!='FIN':raise ValueError('rapport incomplet')
 d={}
 for k,line in zip(champs,lignes[1:-1]):
  a,b=line.split()
  if a!=k:raise ValueError('ordre des champs')
  d[a]=b
 if not re.fullmatch('[a-f0-9]{64}',session) or d['SESSION']!=session:raise ValueError('nouveau démarrage')
 for k,v in dict(RACINE='tmpfs',MONTAGES='0',NON_PROTEGES='0',TRANSFERT='non',FILTRAGE='actif',WEB='0').items():
  if d[k]!=v:raise ValueError(k)
 if d['SURVEILLANCE'] not in ['active','inconnue'] or d['LIEN'] not in ['0','1']:raise ValueError('statut')
 r={'heure':int(1000*time.time()),'surveillance':d['SURVEILLANCE']=='active'}
 for k in 'DISQUES TOTAL DISPONIBLE DUREE RECEPTION EMISSION LIEN'.split():
  if not re.fullmatch('[0-9]{1,16}',d[k]) or int(d[k])>=2**53:raise ValueError(k)
  r[k.lower()]=int(d[k])
 r['charge']=float(d['CHARGE'])
 if not (0<=r['charge']<100000 and 0<=r['disponible']<=r['total'] and r['total']>0 and 0<r['disques']<10000):raise ValueError('valeur hors plage')
 return r
def page(data):
 if data!=(base/'interface.html').read_bytes():raise ValueError('page non conforme')
 return data
class Console:
 def __init__(self,html,session):
  import base64
  self.session=session
  payload=base64.b64encode(page(html))
  self.p=sp.Popen([str(base/'Console')],stdin=sp.PIPE)
  self.p.stdin.write(payload+b'\n');self.p.stdin.flush()
 def publier(self,rapport):
  try:
   m=lire(rapport,self.session)
   self.p.stdin.write(json.dumps(m,allow_nan=False).encode()+b'\n');self.p.stdin.flush()
   return m
  except Exception:
   self.fermer()
   raise
 def fermer(self):
  if not self.p.stdin.closed:self.p.stdin.close()
  try:self.p.wait(3)
  except sp.TimeoutExpired:self.p.terminate();self.p.wait()
