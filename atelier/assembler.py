"""Reconstruit l’atelier hors ligne avec le même formateur que la page LuCI."""
from pathlib import Path
from hashlib import sha256
from base64 import b64encode

racine = Path(__file__).resolve().parent.parent

def rendre():
    page = (racine/'atelier/modele.html').read_text(encoding='utf-8')
    js = (racine/'integration/racine/www/luci-static/resources/view/telstra/cellular.js').read_text(encoding='utf-8')
    bloc = js[js.index('function ultraLang'):js.index('// Fin du')]
    page = page.replace('FORMATEUR', bloc)
    page = page.replace('TRANSLATIONS', (racine/'atelier/en.json').read_text(encoding='utf-8'))
    page = page.replace('OPTIONS', (racine/'integration/options.json').read_text(encoding='utf-8'))
    page = page.replace('INVENTORY', (racine/'inventaire.json').read_text(encoding='utf-8'))
    script = page.split('<script>')[1].split('</script>')[0]
    return page.replace('HASHCODE', b64encode(sha256(script.encode()).digest()).decode())

if __name__ == '__main__':
    (racine/'Atelier.html').write_text(rendre(), encoding='utf-8', newline='\n')
