"""Lecture de la console après validation d'une session RAM existante. Aucun basculement."""
import subprocess as sp,runpy
from pathlib import Path as P
base=P(__file__).resolve().parent
li=runpy.run_path(str(base/'liaison.py'))
class Lecteur:
 def __init__(self,session,appel):
  self.session=session
  self.appel=appel
  self.vue=None
  self.ferme=False
 def actualiser(self):
  try:
   rapport=self.appel('mesures')
   valeurs=li['lire'](rapport,self.session)
   if self.vue and self.vue.p.poll() is not None:self.fin()
   if not self.ferme:
    if self.vue is None:self.vue=li['Console'](self.appel('interface'),self.session)
    self.vue.publier(rapport)
   return valeurs
  except Exception:
   self.fin()
   raise
 def fin(self):
  if self.vue:self.vue.fermer()
  self.ferme=True
