import base64,hashlib,json
from pathlib import Path as P
def rendre(m):
 s=P('source.html').read_text(encoding='utf-8').replace('CAPTURE',json.dumps(m,separators=(',',':')))
 view=P(__file__).resolve().parents[1]/'integration/racine/www/luci-static/resources/view/telstra/cellular.js'
 source=view.read_text(encoding='utf-8')
 s=s.replace('LANGUAGE_HELPER',source[source.index('function ultraLang'):source.index('// Fin des langues.')])
 js=s.split('<script>')[1].split('</script>')[0]
 return s.replace('EMPREINTE',base64.b64encode(hashlib.sha256(js.encode()).digest()).decode())
if __name__=='__main__':
 P('interface.html').write_text(rendre(None),encoding='utf-8',newline='\n')
 P('Apercu.html').write_text(rendre(json.loads(P('capture.json').read_text(encoding='utf-8'))),encoding='utf-8',newline='\n')
