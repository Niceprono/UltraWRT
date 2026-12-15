"""Contrôles locaux sans réseau, sans modem et sans commande d’administration."""
import os
import runpy
import json
import unittest
from pathlib import Path

racine = Path(__file__).resolve().parent.parent
os.chdir(racine / 'console')
li = runpy.run_path('liaison.py')
capture = json.loads(Path('capture.json').read_text(encoding='utf-8'))
session = 'a' * 64
rapport = f'''ULTRAWRT_RAM_1
SESSION {session}
RACINE tmpfs
MONTAGES 0
DISQUES 1
NON_PROTEGES 0
SURVEILLANCE inconnue
TRANSFERT non
FILTRAGE actif
TOTAL 1074432
DISPONIBLE 985912
DUREE 20
CHARGE 0.22
RECEPTION 13166
EMISSION 22636
LIEN 1
WEB 0
FIN
'''

class Controle(unittest.TestCase):
    def test_atelier(self):
        page = runpy.run_path(str(racine / 'atelier/assembler.py'))['rendre']()
        self.assertEqual(page, (racine/'Atelier.html').read_text(encoding='utf-8'))

    def test_console(self):
        rendre = runpy.run_path('page.py')['rendre']
        self.assertEqual(rendre(None), Path('interface.html').read_text(encoding='utf-8'))
        self.assertEqual(rendre(capture), Path('Apercu.html').read_text(encoding='utf-8'))
        self.assertRaises(ValueError, li['page'], b'page modifiee')

    def test_mesure(self):
        v = li['lire'](rapport.encode(),session)
        self.assertEqual(v['disques'],1)
        self.assertFalse(v['surveillance'])
        self.assertNotIn(session, json.dumps(v))

    def test_refus(self):
        for changement in [rapport[:-5],rapport.replace(session,'b'*64),
                rapport.replace('WEB 0','WEB 1'),rapport.replace('NON_PROTEGES 0','NON_PROTEGES 1'),
                rapport.replace('tmpfs','ext4'),rapport.replace('0.22','NaN'),
                rapport.replace('TRANSFERT non','TRANSFERT oui')]:
            with self.subTest(), self.assertRaises(ValueError):
                li['lire'](changement.encode(),session)

    def test_profil(self):
        profil=json.loads((racine/'Profil-initial.json').read_text(encoding='utf-8'))
        self.assertEqual(profil['activation'],[])
        self.assertEqual(profil['mode'],'etude')
        self.assertEqual(len(json.loads((racine/'inventaire.json').read_text(encoding='utf-8'))),864)

if __name__=='__main__':
    unittest.main()
