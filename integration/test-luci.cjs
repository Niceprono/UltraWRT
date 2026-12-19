// SPDX-License-Identifier: GPL-2.0-only
'use strict';
const fs = require('fs'), path = require('path'), assert = require('assert').strict;
const root = path.join(__dirname, 'racine');
const read = p => fs.readFileSync(path.join(root,p),'utf8');
const code = read('www/luci-static/resources/view/telstra/cellular.js');
const acl = JSON.parse(read('usr/share/rpcd/acl.d/luci-app-telstra-cell.json'));
assert.deepEqual(acl['luci-app-telstra-cell'].read,{ubus:{'telstra-cell':['status']}});
assert(!acl['luci-app-telstra-cell'].write);

let inboxReads=0;
let calls = 0, answer, tick, clock = 0;
const wifiCalls=[]; let wifiAnswer={applied:true};
let shieldReads=0,shieldQueued=true;
let shieldData={profile:'standard',enabled:false,active:false,busy:false,rules:0,updated:0,paused:0,auto:false,history:false,
  allow:'',deny:'',adguard:'absent',stats:null,error:''};
const shieldCalls=[];
const slotCalls=[];
let slotData={active:'A',a:[15,1,0,0],b:[14,2,1,1],readonly_b:true};
const rpc = {declare(spec){
  if (spec.object==='ultra-slots') {
    assert.deepEqual(Object.keys(spec),['object','method']);
    assert(['status','fingerprints'].includes(spec.method));
    return async (...args)=>{assert.equal(args.length,0);slotCalls.push(spec.method);return slotData;};
  }
  if (spec.object==='ultra-shield') {
    if (spec.method==='status') {
      assert.deepEqual(spec,{object:'ultra-shield',method:'status'});
      return async()=>{shieldReads++; if (shieldData instanceof Error) throw shieldData; return {...shieldData};};
    }
    assert.deepEqual(spec,{object:'ultra-shield',method:'submit',params:['action','profile','allow','deny','auto','history']});
    return async(...args)=>{shieldCalls.push(args);return {queued:shieldQueued};};
  }
  if (spec.method==='wifi') {
    assert.deepEqual(spec,{object:'ultra-radio',method:'wifi',params:['settings']});
    return async s => {wifiCalls.push(s);if (wifiAnswer instanceof Error) throw wifiAnswer;return wifiAnswer;};
  }
  if (spec.method==='inbox') {
    assert.deepEqual(spec,{object:'telstra-cell',method:'inbox'});
    return async()=>{inboxReads++; return answer.sms;};
  }
  assert.deepEqual(spec,{object:'telstra-cell',method:'status'});
  return () => {
    calls++;
    if (answer instanceof Error) throw answer;
    return answer;
  };
}};
const poll = {add(fn,sec){assert.equal(sec,10);tick=fn;},remove(fn){assert.equal(fn,tick);tick=null;}};
class Element {
  constructor(name){this.name=name;this.attrs={};this.items=[];this.isConnected=true;}
  setAttribute(k,v){this.attrs[k]=String(v);}
  appendChild(v){this.items.push(v);}
  append(...values){this.items.push(...values);}
  replaceChildren(...values){this.items=values;}
  set textContent(s){this.items=[s];}
  get textContent(){return this.items.map(x=>x instanceof Element?x.textContent:x).join(' ');}
  addEventListener(t,fn){this[t]=fn;}
  get all(){return [this,...this.items.flatMap(x=>x instanceof Element?x.all:[])];}
}
const document = {documentElement:{lang:'fr'},createElement:x=>new Element(x),
  createElementNS:(_,x)=>new Element(x),createTextNode:s=>s};
const prefs=new Map();
const storage={getItem:k=>prefs.get(k),setItem:(k,v)=>prefs.set(k,v)};
const windowMock={matchMedia:()=>({matches:false}),confirm:()=>true};
const api=Function('view','rpc','poll','window','document','localStorage','performance',
  code.replace('return view.extend({','return {decodeEcell,captureSummary,sample,csv,placement,readPlaces,controller:view.extend({').trim().slice(0,-1)+'};')(
  {extend:x=>x},rpc,poll,windowMock,document,storage,{now:()=>clock});
// Synthetic serialized ECELL indications only. NR IDs differ in their high word.
const decode=api.decodeEcell;
function notice(second=false) {
  const b=Buffer.alloc(16+8+184+8+376);
  b.writeUInt16LE(0x4410,10); b.writeUInt16LE(b.length-16,14);
  function put(offset,tag,size,value) {
    b.writeUInt16LE(tag,offset); b.writeUInt16LE(size,offset+2);
    if (value) b.writeUInt32LE(value,offset+4);
  }
  put(16,0x106,4,1);put(24,0x8107,180);
  put(208,0x10a,4,2);put(216,0x810b,368);
  for (const [i,p] of [28,220,404].entries()) {
    b[p]=Number(!i || i===(second?1:2));
    b.write('00101',p+1);
    b.writeUInt32LE(987654321,p+8);
    if (i) b.writeUInt32LE(i,p+12);
    b.writeUInt32LE(i?1007:0,p+16);
    b.writeUInt32LE(i?640320:1500,p+(i?20:12));
    b.writeUInt32LE(i===1?0:i?78:3,p+(i?56:52));
  }
  return b;
}
const bytes=b=>Uint8Array.from(b).buffer;
const decoded=decode(bytes(Buffer.concat([notice(),notice(true)])));
assert.equal(decoded.length,2);
assert.deepEqual(decoded[0].lte[0],{alias:'C01',channel:1500,pci:0,state:1,band:'B3'});
assert.equal(decoded[0].nr[0].band,null);
assert.equal(decoded[0].nr[1].band,'n78');
assert.equal(decoded[0].nr[1].state,1);
assert.equal(decoded[1].nr[0].state,1);
assert.equal(decoded[0].nr[0].alias,decoded[1].nr[0].alias);
assert.notEqual(decoded[0].nr[0].alias,decoded[0].nr[1].alias);
assert(!/987654321|00101/.test(JSON.stringify(decoded)));
const masked=notice(); masked.writeUInt16LE(0x107,24);
assert.deepEqual(decode(bytes(masked))[0],decoded[0]);
const invalid=[Buffer.alloc(0),Buffer.alloc(1024*1024+1),notice().subarray(0,-1),
  Buffer.concat([notice(),notice().subarray(0,19)]),Buffer.concat(Array(129).fill(notice()))];
for (const [offset,value] of [[10,0x424],[14,581],[16,0x10a],[18,2],[20,21],[26,0],[26,179],
                              [44,504],[236,1008],[240,3279166],[212,0],[216,0x8107]]) {
  const b=notice();b.writeUInt32LE(value,offset);
  if (offset===16 || offset===216) b.writeUInt16LE(offset===16?4:368,offset+2);
  invalid.push(b);
}
function serialized(kind,values) {
  const chunks=values.map(([tag,bytes])=>{
    const b=Buffer.alloc(Math.ceil((4+bytes.length)/8)*8);
    b.writeUInt16LE(tag);b.writeUInt16LE(bytes.length,2);bytes.copy(b,4);
    return b;
  });
  const b=Buffer.concat([Buffer.alloc(16),...chunks]);
  b.writeUInt16LE(kind,10);b.writeUInt16LE(b.length-16,14);
  return b;
}
const two=Buffer.from([2,0,0,0]),umts=Buffer.alloc(312,41);
const only3=serialized(0x4410,[[0x102,two],[0x103,umts]]);
assert.deepEqual(decode(bytes(only3)),[{umts:2}]);
const mixed=Buffer.concat([notice(),only3.subarray(16)]);
mixed.writeUInt16LE(mixed.length-16,14);
assert.equal(decode(bytes(mixed))[0].umts,2);
const radio=api.captureSummary(decode(bytes(Buffer.concat([mixed,notice(true),only3,notice()]))));
assert.deepEqual(radio.changes,[1]);
assert.equal(radio.seen.get('C01'),3);
const duplex=api.captureSummary([{lte:[{alias:'C01',state:1},{alias:'C01',state:0}]},
  {lte:[{alias:'C02',state:1},{alias:'C03',state:1}]},{lte:[{alias:'C03',state:1}]}]);
assert.equal(duplex.seen.get('C01'),1);
assert.deepEqual(duplex.changes,[]);
const one=Buffer.of(1), dl=Buffer.alloc(24);
dl.writeUInt16LE(78,8);dl.writeUInt16LE(1007,10);dl.writeUInt32LE(640320,12);
const lte=Buffer.alloc(24);
lte.writeUInt16LE(3,8);lte.writeUInt32LE(1500,12);
const ca=serialized(0x440b,[[0x100,one],[0x8104,lte],[0x102,one],[0x106,dl]]);
assert.deepEqual(decode(bytes(ca)),[{carriers:{
  lte:[{band:'B3',channel:1500,pci:0}],nr:[{band:'n78',channel:640320,pci:1007}]}}]);
const badPci=Buffer.from(dl);badPci.writeUInt16LE(1008,10);
invalid.push(serialized(0x4410,[[0x102,two]]),serialized(0x4410,[[0x103,umts]]),
  serialized(0x4410,[[0x102,two],[0x103,umts.subarray(1)]]),
  Buffer.concat([ca,mixed]),Buffer.concat([only3,ca]),
  serialized(0x440b,[[0x102,one],[0x106,badPci]]),
  serialized(0x440b,[[0x102,one],[0x106,dl.subarray(1)]]),
  serialized(0x440b,[[0x100,one],[0x104,dl]]),
  serialized(0x440b,[[0x102,two],[0x103,umts]]),
  serialized(0x440b,[[0x100,one],[0x104,lte],[0x8104,lte]]),
  serialized(0x440b,[[0x101,one],[0x105,lte]]),
  serialized(0x0450,[[0x100,one],[0x104,lte]]));
for (const b of invalid) assert.throws(()=>decode(bytes(b)));
console.log('ECELL · valid frames, aliases, serving roles, privacy and',invalid.length,'invalid captures passed');

const view=api.controller;
const fixture={
  modem:{sim:'READY'},network:{operator:'<b>Test</b>',act:13},nr:{sinr:0,band:'n78',rsrp:-88,rsrq:-10},
  wan:{up:true,device:'ccmni1',uptime:200,rx_bytes:0,tx_bytes:50},system:{cpu_total:10,cpu_idle:4}
};
const richFixture={
  ...fixture,
  network:{operator:'<b>Test</b>',act:13,mode:21,mccmnc:'22802',registration:'home network',registration5g:'refused'},
  carrierCheck:{state:'attached',lock:'not_requested',epsReject:null,mipc:'HOME'},
  ca:{lte_active:true,ca_switch:true,e5g_opt:5,endc:true,nr_available:2,dcnr_restricted:false,vops:true},
  watchdog:{state:'ok',recoveries:1,last_reason:'tx_stall',probe_configured:false},
  cellLock:{active:true,rat:'4G',arfcn:1850,pci:235,persistent:true},
  radioTrial:{lte:[1,3,7,28],nr:[1,28,78],hwLte:[1,3,7,20,28],hwNr:[1,28,78],ratMode:21,persistentMask:true,kind:null,window:null,state:null},
  lte:{band:'B3',earfcn:1850,pci:235,carriers:2,bandwidths:[20,15],total_mhz:35,rsrp:-99,rsrq:-10,sinr:8},
  ecell:{status:'cells',observations:[{rat:'4G',pci:235,arfcn:1850,rsrp:-99,rsrq:-10},{rat:'4G',pci:238,arfcn:2850,rsrp:-118,rsrq:-14}]},
  temps:{soc_max:45.4,md_rf:40.1,md_4g:42.8,md_5g:41.7,ltepa_ntc:39.2,nrpa_ntc:39.3},
  perf:{profile:'lowlatency',tcp_cc:'bbr',qdisc:'cake',flow_offload:false,rfs:32768,ttl_fix:65,
    bench:{samples:10,loss_pct:0,min_ms:20.1,avg_ms:32.4,p95_ms:52.0,max_ms:55.0,jitter_ms:6.2,grade:'A',recommendation:'throughput_or_balanced',profile:'lowlatency'}},
  apn:{apn:'internet',roaming:true},
  dmz:{target_ip:'192.168.1.50'},
  schedule:{mode:'reconnect',hour:4},
  wifi:{enabled:false,ssid:'Le Wi-Fi',country:'CH'},
  sms:{used:1,total:30,messages:[{id:1,unread:true,sender:'CarrierInfo',timestamp:'26/12/17,22:00:00+04',text:'Welcome to 5G'}]},
  wan:{...fixture.wan,mtu:1500,rx_dropped:0,tx_dropped:0}
};
const point = (n,prev,wan={},nr={})=>api.sample({
  ...fixture,wan:{...fixture.wan,uptime:200+10*n,rx_bytes:n*1e7,...wan},
  nr:{...fixture.nr,sinr:n,...nr},system:{cpu_total:10+n*100,cpu_idle:4+n*25}
},prev,1e4*n,1e4*n);
const samples=[];
for(let i=0;i<8;i++) samples.push(point(i,samples.at(-1)));
assert.equal(samples[0].cpu,undefined);
assert.equal(samples[1].cpu,75);
assert.equal(samples[1].rxRate,8);
assert.equal(samples[1].txRate,0);
for (const invalid of [{device:'other'},{rx_bytes:0},{up:false},{rx_bytes:null},{uptime:1}])
  assert.equal(point(8,samples[7],invalid).rxRate,undefined);
assert.equal(point(15,samples[7]).rxRate,undefined);
const avg=api.placement(samples,'nr',0);
assert.equal(avg.count,6);
assert.equal(avg.sinr,4.5);
assert(Math.abs(avg.spread-Math.sqrt(35/12))<.0001);
assert.equal(api.placement(samples,'nr',60000).count,2);
assert.equal(api.placement(samples,'lte',0).count,0);
for (const band of [{band:'n77'},{pci:20},{sinr:255}]) {
  const next=point(8,samples[7],{},band);
  assert(api.placement([...samples,next],'nr',0).count<=1);
}
const report=api.csv(samples);
assert.equal(report.trim().split('\r\n').length,9);
assert(!/ccmni|Test|n78/.test(report));
assert(report.trim().split('\r\n').every(row=>row.split(',').length===13));
prefs.set('ultrawrt.places.v1','{}');
assert.deepEqual(api.readPlaces(),[]);
prefs.set('ultrawrt.places.v1','bad');
assert.deepEqual(api.readPlaces(),[]);
(async()=>{
  assert.equal(view.handleSaveApply,null);assert.equal(view.handleReset,null);assert.equal(view.handleSave,null);
  answer={modem:{sim:'NOT INSERTED'},network:{},wan:{up:false},nr:null};
  const page=view.render(), text=()=>page.textContent;
  const find=(name,label)=>page.all.find(x=>x.name===name&&(!label||x.textContent===label));
  await new Promise(resolve=>setImmediate(resolve));
  assert(text().includes('Absente'));assert(text().includes('Déconnectées'));assert(!text().includes('null'));
  const selector=find('select'),btn=find('button','Actualiser');
  selector.value='en';selector.change();
  assert(text().includes('Not inserted'));assert(text().includes('Disconnected'));
  assert.equal(prefs.get('ultrawrt.language'),'en');assert.equal(calls,1);
  answer=fixture;
  await btn.click();
  assert(text().includes('0 MiB'));assert(text().includes('<b>Test</b>'));assert(!text().includes('Absente'));
  find('button','Mobile').click();assert(text().includes('n78'));assert(text().includes('0 dB'));
  find('button','Overview').click();
  selector.value='fr';selector.change();
  assert(text().includes('0 Mio'));assert.equal(calls,2);
  answer=new Error();await btn.click();assert(text().includes('Lecture indisponible'));assert(!text().includes('n78'));assert(!btn.disabled);
  selector.value='en';selector.change();assert(text().includes('Reading unavailable'));
  selector.value='fr';selector.change();
  answer={};await btn.click();assert(text().includes('Lecture indisponible'));
  assert.equal(calls,4);
  clock=10000;
  document.hidden=true;await tick();assert.equal(calls,4);
  document.hidden=false;
  find('button','Suivi · 10 s').click();await tick();assert.equal(calls,4);
  answer=fixture;
  await Promise.all([btn.click(),btn.click()]);assert.equal(calls,5);
  // Transient background poll errors keep last snapshot until 3 consecutive failures
  find('button','Suivi · 10 s').click();
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(calls,6);
  answer=new Error();
  clock+=10000;await tick();assert(text().includes('Lecture temporairement indisponible'));assert(text().includes('0 Mio'));
  clock+=10000;await tick();assert(text().includes('Lecture temporairement indisponible'));assert(text().includes('0 Mio'));
  clock+=10000;await tick();assert(text().includes('Lecture indisponible'));assert(!text().includes('0 Mio'));
  answer=richFixture;clock+=10000;await tick();assert(text().includes('Dernière lecture'));
  assert(text().includes('Connexion stable'));assert(text().includes('Score signal'));
  assert(page.attrs['class'].includes('uw-simple'));
  find('button','Mode Pro').click();assert(!page.attrs['class'].includes('uw-simple'));
  find('button','Mode Easy').click();assert(page.attrs['class'].includes('uw-simple'));
  find('button','Mode Pro').click();
  find('button','Wi-Fi').click();
  assert(text().includes('Wi-Fi 6 Facile'));assert(text().includes('Activer / Enregistrer le Wi-Fi'));
  find('button','Mobile').click();
  assert(text().includes('Diagnostic opérateur'));assert(text().includes('Aucun code demandé avec cette SIM'));
  assert(text().includes('Service MIPC'));assert(text().includes('22802'));assert(text().includes('Aucun test Internet effectué'));
  selector.value='en';selector.change();
  assert(text().includes('Carrier diagnostics'));assert(text().includes('No code requested with this SIM'));
  selector.value='fr';selector.change();
  assert(text().includes('APN & Itinérance'));assert(text().includes('interrupteur physique'));
  assert(text().includes('EN-DC'));assert(text().includes('20 + 15 MHz'));assert(text().includes('PCI 235'));assert(text().includes('B7 · 2600 MHz'));
  assert(text().includes('5G NSA seul (5)'));assert(text().includes('Gel RX détecté'));
  find('button','Radio').click();
  assert(text().includes('Mode réseau (RAT)'));assert(text().includes('B20'));assert(text().includes('Appliquer et garder (UCI)'));
  assert(text().includes('AT+ECASW'));
  find('button','Mode réseau (RAT)').click();
  assert(text().includes('AT+E5GOPT'));assert(text().includes('5G NSA + SA (7)'));assert(text().includes('Reset RF doux'));
  find('button','Verrouillage de cellule').click();
  assert(text().includes('Saisie manuelle'));
  find('button','Placement').click();
  assert(text().includes('Radar d’alignement 4G + 5G'));assert(text().includes('Score combiné'));
  find('button','Réseau local').click();
  assert(text().includes('Redirection IPv4 (DMZ)'));assert(!text().includes('IP Passthrough'));assert(text().includes('192.168.1.50'));
  find('button','Statistiques').click();
  assert(text().includes('RSRP · 4G / 5G'));
  find('button','Système').click();
  assert(text().includes('Maintenance planifiée'));
  assert(text().includes('cake'));assert(text().includes('bbr'));assert(/32\D?768/.test(text()));assert(text().includes('Modem 5G'));
  assert(text().includes('TTL 65'));assert(text().includes('52 ms'));
  assert.deepEqual(slotCalls,[]);
  await find('button','Lire les emplacements').click();
  assert(text().includes('Essais restants'));assert(text().includes('B en lecture seule'));
  assert(!text().includes('boot_a'));
  const digest='b'.repeat(64);
  slotData={...slotData,boot_a:digest,boot_b:'e'.repeat(64),readonly_b:false};
  selector.value='en';selector.change();
  await find('button','Calculate boot SHA-256 hashes').click();
  assert(text().includes('Write protection for B is unconfirmed'));assert(text().includes(digest));
  assert(!Array.from(prefs.values()).join('').includes(digest));
  slotData={...slotData,boot_b:'<unsafe>'};
  await find('button','Calculate boot SHA-256 hashes').click();
  assert(text().includes('Unable to read slots'));assert(!text().includes(digest));assert(!text().includes('<unsafe>'));
  slotData={error:'record'};
  await find('button','Read slots').click();assert(text().includes('Unknown or unreadable'));
  find('button','Easy').click();assert(!find('button','Read slots'));
  find('button','Pro').click();assert(!text().includes('Unknown or unreadable'));
  selector.value='fr';selector.change();
  assert.deepEqual(slotCalls,['status','fingerprints','fingerprints','status']);
  find('button','SMS').click();
  assert(!text().includes('CarrierInfo'));assert.equal(inboxReads,0);
  await find('button','Afficher les SMS').click();assert.equal(inboxReads,1);
  assert(text().includes('CarrierInfo'));assert(text().includes('Welcome to 5G'));
  find('button','Mobile').click();find('button','SMS').click();
  assert(!text().includes('CarrierInfo'));assert.equal(inboxReads,1);
  const byId=id=>page.all.find(x=>x.attrs.id===id);
  const type=(id,value)=>{const x=byId(id);x.value=value;x.input();};
  // Without a console, risky settings explain the lock. Wi-Fi only asks to confirm.
  for (const tabName of ['Mobile','Radio','Réseau local','Système']) {
    find('button',tabName).click();
    assert(text().includes('Réglages verrouillés'),tabName);
    assert(text().includes('ultra-mobile arm radio 1.1.1.1 --confirm'),tabName);
  }
  find('button','Wi-Fi').click();
  assert(!text().includes('Réglages verrouillés'));
  assert.equal(byId('uw-wifi-apply').disabled,true);
  type('uw-wifi-pass','a'.repeat(8));assert.equal(byId('uw-wifi-apply').disabled,false);
  windowMock.confirm=()=>false;await byId('uw-wifi-apply').click();
  assert.equal(wifiCalls.length,0);assert.equal(byId('uw-wifi-pass').value,'a'.repeat(8));
  windowMock.confirm=()=>true;
  wifiAnswer={applied:false};await byId('uw-wifi-apply').click();
  assert(text().includes('refusé par le modem'));assert.equal(byId('uw-wifi-pass').value,'a'.repeat(8));
  wifiAnswer=new Error();await byId('uw-wifi-apply').click();assert(text().includes('Pas de réponse'));
  wifiAnswer={applied:true};await byId('uw-wifi-apply').click();
  assert(text().includes('Réglage enregistré'));assert.equal(byId('uw-wifi-pass').value,'');
  assert.deepEqual([...new Set(wifiCalls)],['on:CH:'+Buffer.from('Le Wi-Fi').toString('hex')+':'+'61'.repeat(8)]);
  // An armed console enables the typed forms at once, not at the next refresh.
  answer={...richFixture,radioTrial:{...richFixture.radioTrial,kind:'radio',window:'a'.repeat(32)}};
  await btn.click();
  find('button','Wi-Fi').click();
  assert.equal(byId('uw-wifi-ssid').value,'Le Wi-Fi');
  assert.equal(byId('uw-wifi-apply').disabled,true);
  type('uw-wifi-pass','a'.repeat(8));assert.equal(byId('uw-wifi-apply').disabled,false);
  type('uw-wifi-pass','a'.repeat(7));assert.equal(byId('uw-wifi-apply').disabled,true);
  find('button','Mobile').click();
  type('uw-apn-input','-bad');assert.equal(byId('uw-apn-apply').disabled,true);
  type('uw-apn-input','orange');assert.equal(byId('uw-apn-apply').disabled,false);
  find('button','Réseau local').click();
  type('uw-bridge-ip','8.8.8.8');assert.equal(byId('uw-bridge-apply').disabled,true);
  for(const ip of ['192.168.1.255','192.168.1.999','192.168.999.11']){
    type('uw-bridge-ip',ip);assert.equal(byId('uw-bridge-apply').disabled,true);
  }
  type('uw-bridge-ip','192.168.1.60');assert.equal(byId('uw-bridge-apply').disabled,false);
  find('button','Captures').click();
  clock+=15000;await tick();await btn.click();
  assert.equal(calls,12);
  assert(text().includes('Aucune capture'));
  assert.equal(shieldReads,0);
  const dns=id=>byId('uw-shield-'+id);
  find('button','Mode Easy').click();
  await find('button','Shield').click();
  assert.equal(shieldReads,1); assert(!dns('adguard')); assert(!dns('pause'));
  assert.equal(dns('history').attrs['aria-pressed'],'false');
  for (const input of ['https://bad.net','evil.com;cmd','*.domain.org','home.arpa','a.local','a.test','a.lan','a.invalid','a.localhost',
    '127.0.0.1','-bad.org','bad-.org','a'.repeat(64)+'.org',Array.from({length:65},(_,i)=>i+'.org').join(',')]) {
    type('uw-shield-allow',input);
    assert(dns('enable').disabled,input);
    await dns('enable').click();
  }
  assert.equal(shieldCalls.length,0);
  type('uw-shield-allow','Shop.Example.org\nshop.example.org');
  type('uw-shield-deny','shop.example.org');
  assert(dns('enable').disabled);
  type('uw-shield-deny','ads.example.org');
  dns('auto').click(); dns('history').click(); dns('family').click();
  clock+=10000; await tick(); assert.equal(calls,12); assert.equal(shieldReads,2);
  assert.equal(dns('deny').value,'ads.example.org');
  windowMock.confirm=()=>false;await dns('enable').click();assert.equal(shieldCalls.length,0);
  windowMock.confirm=()=>true;
  shieldData.busy=true;
  await dns('enable').click();
  assert.deepEqual(shieldCalls.pop(),['enable','family','shop.example.org','ads.example.org','1','1']);
  assert(dns('enable').disabled);assert(!text().includes('Filtrage actif'));
  Object.assign(shieldData,{busy:false,enabled:true,active:true,profile:'family',history:true,rules:1234,
    stats:{total:2,hourly:Array(24).fill(0),daily:Array(30).fill(0),top:[['ads.example.org',2],['<b>Unsafe</b>',3]]}});
  await btn.click();assert(text().includes('Filtrage actif'));assert(text().includes('ads.example.org'));assert(!text().includes('Unsafe'));
  for (const op of ['clear','refresh','pause','disable']) {
    await dns(op).click();assert.deepEqual(shieldCalls.pop(),[op,'standard','','','0','0']);
  }
  shieldData.paused=900;shieldData.active=false;
  await btn.click();assert(text().includes('15 min'));assert(!dns('pause'));
  await dns('resume').click();assert.deepEqual(shieldCalls.pop(),['resume','standard','','','0','0']);
  find('button','Mode Pro').click();dns('adguard').click();
  assert(dns('enable').disabled);assert(!dns('deny'));
  shieldData.adguard='ready';shieldData.paused=0;
  await btn.click();shieldQueued=false;await dns('enable').click();
  assert.deepEqual(shieldCalls.pop(),['enable','adguard','','','0','0']);assert(text().includes('Demande refusée'));
  shieldQueued=true;await dns('enable').click();
  shieldData.profile='adguard';shieldData.error='recovered';shieldData.history=false;
  await btn.click();find('button','Mode Easy').click();
  assert(text().includes('Retour au DNS classique'));assert(!dns('enable'));assert(!dns('disable'));
  selector.value='en';selector.change();assert(text().includes('Standard DNS restored'));
  shieldData=new Error();await btn.click();assert(text().includes('Shield unavailable'));assert(!dns('enable'));
  assert(!JSON.stringify([...prefs]).includes('example.org'));
  find('button','Mobile').click();clock+=10000;const n=shieldReads;await tick();assert.equal(shieldReads,n);
  page.isConnected=false;await tick();assert.equal(tick,null);
  console.log('OK · ACL, FR/EN, polling, débits, CPU, placement, CSV, Shield et AdGuard');
})().catch(e=>{console.error(e);process.exitCode=1;});
