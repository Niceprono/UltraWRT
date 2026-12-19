# SPDX-License-Identifier: GPL-2.0-only
"""Render the actual LuCI view with synthetic counters, without LuCI or a server."""
from pathlib import Path
import sys

if len(sys.argv) not in (2, 3) or (len(sys.argv)==3 and sys.argv[2] not in ('--captures','--shield')):
    raise SystemExit('Usage: dashboard-demo.py OUTPUT.html [--captures|--shield]')

view = Path(__file__).resolve().parents[1] / 'integration/racine/www/luci-static/resources/view/telstra/cellular.js'
source = view.read_text(encoding='utf-8')
source=source.replace('const simulation = false;', 'const simulation = true;')
# ECELL demo frames. No subscriber data or source device required.
def sample_capture():
    import struct
    def field(tag, value):
        raw=struct.pack('<HH', tag, len(value))+value
        return raw+bytes(-len(raw)%8)
    def cell(nr, identity, state, pci, channel, band):
        buf=bytearray(184 if nr else 180)
        buf[0]=state
        buf[1:6]=b'00101'
        struct.pack_into('<Q' if nr else '<I',buf,8,identity)
        struct.pack_into('<I',buf,16,pci)
        struct.pack_into('<I',buf,20 if nr else 12,channel)
        struct.pack_into('<I',buf,56 if nr else 52,band)
        struct.pack_into('<I',buf,60 if nr else 56,1 if state==1 else 0)
        return buf
    def frame(idx):
        # Preserve the identity of each cell as the reported role changes.
        lte=[cell(False,102,int(idx>=4),41,6300,20),cell(False,101,int(idx<4),66,1500,3)]
        if idx not in (3,4,5):
            lte.append(cell(False,103,0,0,2850,7))
        nr=[cell(True,2**32+13,int(idx in (0,6,7)),213,640320,78),
            cell(True,2**33+13,int(idx not in (0,6,7)),377,640320,78)]
        if idx<5:
            nr.append(cell(True,211,0,213,155610,28 if idx!=2 else 0))
        values=b''
        for tag, group in [(0x106,lte),(0x10a,nr)]:
            values+=field(tag,struct.pack('<I',len(group)))+field(0x8001+tag,b''.join(group))
        return struct.pack('<10xH2xH',0x4410,len(values))+values
    return b''.join(frame(i) for i in range(8))


if '--captures' in sys.argv[2:]:
    import base64
    encoded=base64.b64encode(sample_capture()).decode('ascii')
    source=source.replace('const exampleCapture = null;',
        "const exampleCapture = () => Uint8Array.from(atob('"+encoded+"'), c=>c.charCodeAt(0)).buffer;")
    source=source.replace("let tab = 'home'", "let tab = 'captures'")

if '</script' in source.lower():
    raise SystemExit('Cannot embed this source')
page = """<!doctype html>
<html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>UltraWRT · Simulation</title>
<style>
body{margin:0;background:#ecf1f4;color:#172937;font:14px system-ui}
body:has(.uw-dark){background:#0a1821}
header{position:sticky;top:0;z-index:10;text-align:center;background:#fce9b6;color:#583d0b;font-weight:650;padding:9px}
main{max-width:1240px;margin:0 auto}button,select,input{font:inherit}
</style>
</head><body>
<header>SIMULATION · Données fictives / Sample data · Hors ligne / Offline</header>
<main></main>
<script>
(() => {
  // Use an isolated, non-persistent store to avoid mixing real and sample locations.
  const data = new Map();
  const localStorage = {getItem:k=>data.get(k),setItem:(k,v)=>data.set(k,v),removeItem:k=>data.delete(k)};
  const view={extend:x=>x}, ui={menu:{load:async()=>({})}};
  const L={resolveDefault:(p,v)=>p.catch(()=>v)};
  const timers=new Map();
  const poll={add:(f,s)=>timers.set(f,setInterval(f,s*1000)),remove:f=>clearInterval(timers.get(f))};
  let n=0,rx=0,tx=0,last=window.performance.now();
  // Simulation only. State exists for this page and no DNS requests are issued.
  const shield={enabled:true,active:true,profile:'standard',allow:'shop.example.org',deny:'',
    auto:false,history:true,busy:false,error:'',adguard:'absent',paused:0,
    updated:Math.floor(window.Date.now()/1000),rules:90000,
    stats:{total:72,top:[['ads.example.org',50],['metrics.example.org',22]],
      hourly:Array.from({length:24},(_,i)=>i%4),daily:Array.from({length:30},(_,i)=>i>=28?36:0)}};
  let resumeAt=0;
  function demoShield(method,verb,profile,allow,deny,auto,history) {
    const now=Math.floor(window.Date.now()/1000);
    if(method==='status') {
      shield.paused=Math.max(0,resumeAt-now);
      shield.active=shield.enabled && !shield.paused;
      return {...shield};
    }
    if(method!=='submit'||profile==='adguard') return {queued:false};
    if(verb==='enable') Object.assign(shield,{enabled:true,profile,allow,deny,auto:auto==='1',
      history:history==='1',rules:{standard:90000,strict:160000,family:180000}[profile]});
    if(verb==='disable') shield.enabled=false;
    if(verb==='refresh'||verb==='enable') shield.updated=now;
    if(verb==='pause') resumeAt=now+900;
    if(['enable','resume','disable'].includes(verb)) resumeAt=0;
    if(!shield.history||['pause','disable','clear'].includes(verb))
      shield.stats={total:0,top:[],hourly:Array(24).fill(0),daily:Array(30).fill(0)};
    return {queued:true};
  }
  const rpc={declare:spec=>spec.object==='ultra-shield'?async(...args)=>demoShield(spec.method,...args):async()=>{
    n++; last=window.performance.now(); rx+=Math.round(8e7+5e7*Math.sin(n)); tx+=Math.round(9e6+6e6*Math.cos(n));
    return {modem:{sim:'READY',antenna:'internal'},network:{operator:'Demo Mobile',act:13,registration:'home network',mode:19},
      radioTrial:{lte:[1,3,5,7,8,20,28,32,38,40,41],nr:[1,3,5,7,8,20,28,38,40,41,77,78,79]},
      cells:[{rat:'4G',pci:41,arfcn:6300,band:'B20',rsrp:-101,rsrq:-14},{rat:'5G',pci:377,arfcn:640320,band:'n78',rsrp:-93,rsrq:-11},
        {rat:'4G',pci:197,arfcn:2850,band:'B7',rsrp:-97,rsrq:-9},{rat:'5G',pci:213,arfcn:155610,band:'n28',rsrp:-104,rsrq:-16}],
      nr:{band:'n78',pci:213,arfcn:640320,rsrp:-87,rsrq:-12,sinr:15+Math.cos(n),rssi:-74},
      lte:{band:'B3',pci:66,earfcn:1500,rsrp:-94,rsrq:-9,sinr:10+Math.sin(n),rssi:-80,carriers:2,bandwidths:[15,20]},
      system:{cpu_total:n*100,cpu_idle:n*74,slot:'A',release:'25.12.6',kernel:'6.12.122',uptime:n*10+5000,
        memory_total:512e6,memory_available:338e6,storage_total:100e6,storage_free:86e6,clients:5,
        interfaces:[{name:'br-lan',up:true},{name:'ccmni1',up:true}]},
      temps:{soc_max:43,md_rf:39},wan:{up:true,device:'ccmni1',rx_bytes:rx,tx_bytes:tx,uptime:10*n+50}};
  }};
  const performance={now:()=>n*10000+window.performance.now()-last};
  const start=window.Date.now()-19*10000;
  class Date extends window.Date {static now(){return start+10000*n;}}
  const module=(()=>{\n""" + source + """
  })();
  module.load().then(async menu=>{
    document.querySelector('main').append(module.render(menu));
    const tab=window.location.hash==='#cell'?'uw-mode-cell':'uw-mode-bands';
    document.querySelectorAll('.uw-nav button')[2].click();
    for(let i=0;i<18;i++) {
      await new Promise(resolve=>setTimeout(resolve,0));
      const button=[...document.querySelectorAll('button')].find(b=>b.textContent.trim()==='Actualiser');
      if(button) button.click();
      if(i===17) document.getElementById(tab)?.click();
    }
  });
})();
</script></body></html>
"""
if '--captures' in sys.argv[2:]:
    start=page.index('    const tab=window.location.hash')
    page=page[:start]+page[page.index('  });\n})();',start):]
    page=page.replace("SIMULATION · Données fictives / Sample data · Hors ligne / Offline",
                      "UltraWRT · Démo hors ligne / Offline demo · Données fictives hors imports / Simulated unless imported")
if '--shield' in sys.argv[2:]:
    start=page.index('    const tab=window.location.hash')
    page=page[:start]+'''    document.querySelector('[data-tab="shield"]').click();
''' + page[page.index('  });\n})();',start):]
with Path(sys.argv[1]).open('x',encoding='utf-8') as f:
    f.write(page)
