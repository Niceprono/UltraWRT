"""Génère uniquement un diff dans le dossier courant. Aucun programme du portage n'est lancé."""
from pathlib import Path
import difflib,hashlib,json,sys
base=Path(__file__).resolve().parent
ref=json.loads((base/'references.json').read_text(encoding='utf-8'))
src=Path(sys.argv[1]).resolve(strict=True)
profile=json.loads(Path(sys.argv[2]).read_text(encoding='utf-8')) if len(sys.argv)>2 else json.loads((base.parent/'Profil-initial.json').read_text(encoding='utf-8'))
options={o[0]:o for o in json.loads((base/'options.json').read_text(encoding='utf-8'))}
def check(ok,msg):
    if not ok: raise SystemExit(msg)
check(profile['format']=='ultrawrt-atelier-v1' and profile['mode']=='etude' and profile['cible']=='telstra,meteor2' and profile['activation']==[],'Profil refusé')
ids=profile['options']
check(isinstance(ids,list) and len(ids)==len(set(ids)) and all(i in options for i in ids),'Option non reconnue')
for name,h in ref['sha256'].items():
    check(hashlib.sha256((src/name).read_bytes()).hexdigest()==h,'Source différente de la référence pour '+name)
root=base/'racine'
acl='usr/share/rpcd/acl.d/luci-app-telstra-cell.json'
menu='usr/share/luci/menu.d/luci-app-telstra-cell.json'
js='www/luci-static/resources/view/telstra/cellular.js'
data=json.loads((root/acl).read_text(encoding='utf-8'))['luci-app-telstra-cell']
check(set(data)=={'description','read'} and data['read']=={'ubus':{'telstra-cell':['status']}},'Accès inattendu')
check(json.loads((root/menu).read_text(encoding='utf-8'))['admin/network/telstra-cellular']['action']['path']=='telstra/cellular','Menu non conforme')
translation=(base/'traductions.txt').read_text(encoding='utf-8').splitlines()
check(translation==['luci-i18n-base-fr','luci-i18n-firewall-fr','luci-i18n-upnp-fr'],'Traductions inattendues')
index=json.loads((base/'index-fr.json').read_text(encoding='utf-8'))
check(all(p in index for p in translation),'Traduction non référencée')
builder='openwrt612/build-in-container.sh'
before=(src/builder).read_text(encoding='utf-8')
anchor='P="$P fping"'
check(before.count(anchor)==1,'Dépendances modifiées')
new=before.replace(anchor,'P="$P curl '+' '.join(translation)+'"\n'+anchor)
startup='for s in 05telstra-data'
check(new.count(startup)==1, 'Séquence de démarrage inattendue')
new=new.replace(startup, 'ln -s ../init.d/ultra-shield "$R/etc/rc.d/S99ultra-shield"\n'
                'ln -s ../init.d/ultra-shield "$R/etc/rc.d/K10ultra-shield"\n'+startup)
updates={builder:new}
for f in (acl,menu,js,'usr/libexec/rpcd/telstra-cell'): updates['full/cell/'+f]=(root/f).read_text(encoding='utf-8')
def diff(k,v):
    return ''.join(difflib.unified_diff((src/k).read_text(encoding='utf-8').splitlines(True),v.splitlines(True),'a/'+k,'b/'+k))
patch=''.join(diff(k,v) for k,v in updates.items())
patch+=(base/'mobile/passive-monitor.patch').read_text(encoding='utf-8')
def add_file(source, target, mode='100755'):
    check(not (src/target).exists(), 'Outil déjà présent en amont')
    content=(base/source).read_text(encoding='utf-8')
    check((mode=='100644' or content.startswith('#!/bin/sh\n') or
           (source=='shield/shield.init' and content.startswith('#!/bin/sh /etc/rc.common\n'))) and content.endswith('\n'), 'Script incomplet')
    return (f'diff --git a/{target} b/{target}\nnew file mode {mode}\n' +
            ''.join(difflib.unified_diff([],content.splitlines(True),'/dev/null','b/'+target)))
prefix='openwrt612/files/usr/'
patch+=add_file('mobile/wan.sh', prefix+'libexec/telstra/wan.sh','100644')
patch+=add_file('mobile/ultra-mobile', prefix+'sbin/ultra-mobile')
patch+=add_file('mobile/ultra-tune', prefix+'sbin/ultra-tune')
patch+=add_file('mobile/ultra-radio', prefix+'libexec/rpcd/ultra-radio')
patch+=add_file('mobile/ultra-radio.json', prefix+'share/rpcd/acl.d/ultra-radio.json','100644')
patch+=add_file('mobile/plmn.tsv', prefix+'share/telstra/plmn.tsv','100644')
patch+=add_file('mobile/ultra-cell.c', 'full/at/ultra-cell.c','100644')
sdk='sdk-build.sh'
patch+=diff(sdk,(src/sdk).read_text(encoding='utf-8')+'''# Build the two fixed-grammar helpers with the same OpenWrt toolchain.
for helper in telstra-bands ultra-cell; do
    "$CC" -Os -Wall -Wextra -Werror -o "/exp/out/$helper" "/exp/full/at/$helper.c" -ldl
    "${CC%gcc}strip" "/exp/out/$helper"
done
''')
mac='openwrt612/build-mac.sh'
stage=(src/mac).read_text(encoding='utf-8')
# Never let an absent version header select the legacy kernel or reuse its APK.
version=ref['noyau']
check(version=='6.12.122','Version du noyau non approuvée (CVE-2026-139281)')
fallback='[ -n "$KV" ] || KV=6.12.118'
stub='openwrt612/make-stub-apk.sh'
cached='[ -s openwrt612/work/telstra-kernel-612.apk ] || bash '+stub
apk=(src/stub).read_text(encoding='utf-8')
check(stage.count(fallback)==stage.count(cached)==apk.count('V=6.12.118')==1,'Référence du noyau modifiée')
stage=stage.replace(fallback, f'[ "$KV" = "{version}" ] || {{ echo "Kernel version rejected" >&2; exit 1; }}')
stage=stage.replace(cached,'bash '+stub)
patch+=diff(stub,apk.replace('V=6.12.118','V='+version))
marker='# 3. MT7915 firmware'
check(stage.count(marker)==1,'Étape de préparation introuvable')
patch+=diff(mac,stage.replace(marker,'[ ! -x out/ultra-cell ] || cp -a out/ultra-cell "$R/usr/libexec/telstra/ultra-cell"\n'+marker))
patch+=add_file('extensions/ultra-extensions', prefix+'sbin/ultra-extensions')
for tool in ('ultra-shield','ultra-shield-lists','ultra-shield-stats','ultra-adguard'):
    patch+=add_file('shield/'+tool, prefix+'sbin/'+tool)
patch+=add_file('shield/shield.init','openwrt612/files/etc/init.d/ultra-shield')
patch+=add_file('shield/shield.rpc',prefix+'libexec/rpcd/ultra-shield')
patch+=add_file('shield/ultra-shield.json',prefix+'share/rpcd/acl.d/ultra-shield.json','100644')
selection=[{'fonction':options[i][1],'etat':options[i][3],'paquets_a_evaluer':options[i][5]} for i in ids]
check(all(p in index for f in selection for p in f['paquets_a_evaluer'] if p.startswith(('luci-app-','luci-i18n-'))),'Paquet absent du relevé')
for name in ['interface-fr.patch','selection.json']: check(not Path(name).exists(),name+' existe déjà')
with open('interface-fr.patch','x',encoding='utf-8',newline='\n') as f:f.write(patch)
with open('selection.json','x',encoding='utf-8',newline='\n') as f:json.dump({'mode':'etude','activation':[],'selection':selection},f,ensure_ascii=False,indent=2)
print(len(ref['sha256']),'sources vérifiées, correctif de la vue et du modem,',len(ids),'options évaluées, aucune activation')
