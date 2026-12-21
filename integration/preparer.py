"""Génère uniquement un diff dans le dossier courant. Aucun programme du portage n'est lancé."""
from pathlib import Path
import difflib,hashlib,json,re,sys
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
# dropbear, base-files, fstools and mtd are frozen per point release: move the
# tools archive, the SDK and the package indexes together.
openwrt=ref['openwrt']
check(openwrt=='25.12.7','Version OpenWrt non approuvée (GHSA-788h-w5m4-j5xv)')
archives={'setup/fetch-tools.sh':f'openwrt-{openwrt}-armsr-armv8-generic-targz-rootfs.tar.gz',
          'sdk-build.sh':f'openwrt-sdk-{openwrt}-mediatek-filogic_gcc-14.3.0_musl.Linux-x86_64.tar.zst'}
check(set(ref['archives'])==set(archives.values()) and
      all(re.fullmatch('[0-9a-f]{64}',h) for h in ref['archives'].values()),'Archives OpenWrt non épinglées')
def release(name):
    text=(src/name).read_text(encoding='utf-8')
    check(text.count('25.12.6')==3,'Version OpenWrt amont modifiée dans '+name)
    return text.replace('25.12.6',openwrt)
def pinned(name,file,anchor):
    # Upstream compares with a list from the same server. Also require our own pin.
    text=release(name)
    check(text.count(anchor)==1,'Contrôle amont modifié dans '+name)
    digest=ref['archives'][archives[name]]
    return text.replace(anchor,f'[ "$(sha256sum {file} | cut -d" " -f1)" = {digest} ] || '
                        '{ echo "UltraWRT: archive differs from the pinned SHA-256" >&2; exit 1; }\n'+anchor)
builder='openwrt612/build-in-container.sh'
before=release(builder)
anchor='P="$P fping"'
check(before.count(anchor)==1,'Dépendances modifiées')
new=before.replace(anchor,'P="$P curl '+' '.join(translation)+'"\n'+anchor)
startup='for s in 05telstra-data'
check(new.count(startup)==1, 'Séquence de démarrage inattendue')
new=new.replace(startup, 'ln -s ../init.d/ultra-shield "$R/etc/rc.d/S99ultra-shield"\n'
                'ln -s ../init.d/ultra-shield "$R/etc/rc.d/K10ultra-shield"\n'+startup)
# Vendor files are matched to their exact path, never a hash anywhere in a list.
vendor=(src/'ram/modem.list').read_text(encoding='ascii').splitlines()
ubus=[line.split()[0] for line in vendor if line.split()[1:]==['lib/libubus.so.20210603']]
check(len(ubus)==1 and re.fullmatch('[0-9a-f]{64}(,[0-9a-f]{64})*',ubus[0]),'Référence libubus invalide')
guard="""# UltraWRT vendor check
lib="$R/opt/telstra/lib/libubus.so.20210603"
[ -f "$lib" ] && [ ! -L "$lib" ] || { echo "Missing vendor libubus" >&2; exit 1; }
case "$(sha256sum < "$lib" | cut -d' ' -f1)" in
    @HASHES@) ;;
    *) echo "Unknown vendor libubus" >&2; exit 1 ;;
esac
# End UltraWRT vendor check
""".replace('@HASHES@',ubus[0].replace(',','|'))
anchor='ck "modem programs present'
check(new.count(anchor)==1 and '99telstra-bandsteer' in new, 'Contrôles amont modifiés')
updates={builder:new.replace(anchor,guard+anchor)}
for f in (acl,menu,js,'usr/libexec/rpcd/telstra-cell'): updates['full/cell/'+f]=(root/f).read_text(encoding='utf-8')
def diff(k,v):
    return ''.join(difflib.unified_diff((src/k).read_text(encoding='utf-8').splitlines(True),v.splitlines(True),'a/'+k,'b/'+k))
tools='setup/fetch-tools.sh'
updates[tools]=pinned(tools,'$F','rm -rf /b/tools && ')
patch=''.join(diff(k,v) for k,v in updates.items())
patch+=(base/'mobile/passive-monitor.patch').read_text(encoding='utf-8')
def add_file(source, target, mode='100755'):
    check(not (src/target).exists(), 'Outil déjà présent en amont')
    content=(base/source).read_text(encoding='utf-8')
    check((mode=='100644' or content.startswith('#!/bin/sh\n') or
           (source in ('shield/shield.init','usage/usage.init') and content.startswith('#!/bin/sh /etc/rc.common\n'))) and content.endswith('\n'), 'Script incomplet')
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
sdk_source=pinned(sdk,'sdk.tar.zst','[ -d $N ] || tar --zstd')
check(sdk_source.count('-o /exp/out/telstra-bands ')==1,'Compilation amont des bandes absente')
patch+=diff(sdk,sdk_source+'''# The port already builds telstra-bands. Only add the UltraWRT helper.
"$CC" -Os -Wall -Wextra -Werror -o /exp/out/ultra-cell /exp/full/at/ultra-cell.c -ldl
"${CC%gcc}strip" /exp/out/ultra-cell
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
# Image 8 may contain aqrd. The 6.12 target uses the kernel Realtek PHY
# driver and the port explicitly requires exactly six modem executables.
programs=('ccci_fsd','ccci_mdinit','mipc_wan_cli','mtk_netagent','nvram_daemon','thermal_core')
anchor='for p in opt/telstra etc/thermal/thermal.conf'
check(stage.count(anchor)==1,'Import des programmes vendeur modifié')
stage=stage.replace(anchor, 'for p in opt/telstra/lib ' +
                    ' '.join('opt/telstra/bin/'+p for p in programs)+' etc/thermal/thermal.conf')
marker='# 3. MT7915 firmware'
check(stage.count(marker)==1,'Étape de préparation introuvable')
patch+=diff(mac,stage.replace(marker,'[ ! -x out/ultra-cell ] || cp -a out/ultra-cell "$R/usr/libexec/telstra/ultra-cell"\n'+marker))
patch+=add_file('extensions/ultra-extensions', prefix+'sbin/ultra-extensions')
for tool in ('ultra-shield','ultra-shield-lists','ultra-shield-stats','ultra-adguard'):
    patch+=add_file('shield/'+tool, prefix+'sbin/'+tool)
patch+=add_file('shield/shield.init','openwrt612/files/etc/init.d/ultra-shield')
patch+=add_file('shield/shield.rpc',prefix+'libexec/rpcd/ultra-shield')
patch+=add_file('shield/ultra-shield.json',prefix+'share/rpcd/acl.d/ultra-shield.json','100644')
patch+=add_file('slots/ultra-slots','openwrt612/files/usr/libexec/rpcd/ultra-slots')
patch+=add_file('slots/ultra-slots.json','openwrt612/files/usr/share/rpcd/acl.d/ultra-slots.json','100644')
patch+=add_file('usage/ultra-usage','openwrt612/files/usr/sbin/ultra-usage')
patch+=add_file('usage/usage.init','openwrt612/files/etc/init.d/ultra-usage')
patch+=add_file('usage/usage.config','openwrt612/files/etc/config/ultra_usage','100644')
patch+=add_file('selftest/ultra-selftest','openwrt612/files/usr/sbin/ultra-selftest')
patch+=add_file('inbox/ultra-inbox.json','openwrt612/files/usr/share/rpcd/acl.d/ultra-inbox.json','100644')
selection=[{'fonction':options[i][1],'etat':options[i][3],'paquets_a_evaluer':options[i][5]} for i in ids]
check(all(p in index for f in selection for p in f['paquets_a_evaluer'] if p.startswith(('luci-app-','luci-i18n-'))),'Paquet absent du relevé')
for name in ['interface-fr.patch','selection.json']: check(not Path(name).exists(),name+' existe déjà')
with open('interface-fr.patch','x',encoding='utf-8',newline='\n') as f:f.write(patch)
with open('selection.json','x',encoding='utf-8',newline='\n') as f:json.dump({'mode':'etude','activation':[],'selection':selection},f,ensure_ascii=False,indent=2)
print(len(ref['sha256']),'sources vérifiées, correctif de la vue et du modem,',len(ids),'options évaluées, aucune activation')
