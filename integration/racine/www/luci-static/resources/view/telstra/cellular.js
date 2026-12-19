'use strict';
'require view';
'require rpc';
'require poll';
'require ui';

var statusMobile = rpc.declare({object:'telstra-cell',method:'status'});

// Ce formateur commun n'insère aucun HTML provenant du modem.
// Partagé par LuCI, l’atelier et la console hors ligne.
function ultraLang(preference) {
  var key='ultrawrt.language', saved;
  try { saved=localStorage.getItem(key); } catch (e) { /* stockage facultatif */ }
  var lang=saved==='en'||saved==='fr' ? saved : /^en(?:[-_]|$)/i.test(preference||'') ? 'en' : 'fr';
  return {
    get code() { return lang; },
    get locale() { return lang==='en' ? 'en-GB' : 'fr-FR'; },
    t:function(fr,en) { return lang==='en' ? en : fr; },
    set:function(code) {
      if (code!=='fr' && code!=='en') return;
      lang=code;
      try { localStorage.setItem(key,lang); } catch(e) { /* session seule */ }
    }
  };
}
// Fin des langues.
function fiche(s,ui) {
  var t=ui.t;
  var vide='—';
  function choix(obj,k) { return Object.prototype.hasOwnProperty.call(obj,k) ? obj[k] : vide; }
  function texte(v) {return typeof v==='string' && v.trim() ? v.replace(/[\u0000-\u001f\u202a-\u202e\u2066-\u2069]/g,'').slice(0,64) : vide;}
  function unite(v,u) {return Number.isFinite(v) ? v.toLocaleString(ui.locale,{maximumFractionDigits:2})+' '+u : vide;}
  function volume(v) {return Number.isFinite(v)&&v>=0 ? (v>=1073741824?unite(v/1073741824,t('Gio','GiB')):unite(v/1048576,t('Mio','MiB'))) : vide;}
  function duree(n) {return Number.isFinite(n)&&n>=0 ? Math.floor(n/3600)+' h '+Math.floor(n/60%60)+' min' : vide;}
  function radio(x,nom) {
    x=x||{};
    return [nom,[[t('Bande','Band'),texte(x.band)],[t('Puissance · RSRP','Power · RSRP'),unite(x.rsrp,'dBm')],[t('Qualité · RSRQ','Quality · RSRQ'),unite(x.rsrq,'dB')],[t('Signal/bruit · SINR','Signal to noise and interference · SINR'),unite(x.sinr,'dB')]]];
  }
  s=s||{};
  var m=s.modem||{}, n=s.network||{}, w=s.wan||{}, temp=s.temps||{};
  return [
    [t('Connexion','Connection'),[[t('Données mobiles','Mobile data'),w.up===true?t('Connectées','Connected'):w.up===false?t('Déconnectées','Disconnected'):vide],
      [t('Carte SIM','SIM card'),choix({'READY':t('Prête','Ready'),'NOT INSERTED':t('Absente','Not inserted'),'SIM PIN':t('Code PIN requis','PIN required'),'SIM PUK':t('Code PUK requis','PUK required'),'NOT READY':t('Indisponible','Unavailable')},m.sim)],
      [t('Opérateur','Carrier'),texte(n.operator)===vide?texte(n.mccmnc):texte(n.operator)],
      [t('Enregistrement','Registration'),choix({'not registered':t('Non enregistré','Not registered'),'home network':t('Réseau habituel','Home network'),'searching':t('Recherche en cours','Searching'),'refused':t('Refusé','Denied'),'roaming':t('Itinérance','Roaming')},n.registration)],
      [t('Technologie annoncée','Reported technology'),n.tech==='unknown'?vide:texte(n.tech)]]],
    ['Modem',[[t('Micrologiciel','Firmware'),texte(m.firmware)],[t('Antenne','Antenna'),choix({external:t('Externe','External'),internal:t('Interne','Internal')},m.antenna)],
      [t('Mode demandé','Requested mode'),choix({3:t('4G seule','4G only'),15:t('5G seule','5G only'),19:t('4G et 5G','4G and 5G'),21:t('3G, 4G et 5G','3G, 4G and 5G')},n.mode)],
      [t('Sélection des bandes','Band selection'),s.bandsteer && typeof s.bandsteer.enabled==='boolean'?(s.bandsteer.enabled?t('Préférences actives','Preferences enabled'):t('Toutes les bandes','All bands')):vide]]],
    radio(s.nr,'5G · NR'), radio(s.lte,'4G · LTE'),
    [t('Trafic de l’interface','Interface traffic'),[[t('Durée de connexion','Connection time'),duree(w.uptime)],[t('Réception','Received'),volume(w.rx_bytes)],[t('Envoi','Sent'),volume(w.tx_bytes)]]],
    [t('Températures','Temperatures'),[[t('Processeur','Processor'),unite(temp.soc_max,'°C')],['Radio',unite(temp.md_rf,'°C')],[t('Amplificateur 5G','5G amplifier'),unite(temp.nrpa_ntc,'°C')],[t('Amplificateur 4G','4G amplifier'),unite(temp.ltepa_ntc,'°C')]]]
  ];
}
// Fin du formateur commun.

// Keep the shared formatter above independent from LuCI and the DOM.
const missing = '—';
const limit = 180, windowSize = 6;
const signals = ['sinr', 'rsrp', 'rsrq'];
const valid = (v, low, high) => Number.isFinite(v) && low <= v && v <= high;
const counter = v => Number.isSafeInteger(v) && v >= 0;
const clean = x => typeof x === 'string' && x.trim()
  ? x.replace(/[\u0000-\u001f\u202a-\u202e\u2066-\u2069]/g, '').slice(0, 64) : missing;
const cleanText = (x, max = 240) => typeof x === 'string' && x.trim()
  ? x.replace(/[\u0000-\u001f\u202a-\u202e\u2066-\u2069]/g, '').slice(0, max) : missing;

// 3GPP TS 36.101 / TS 38.104 downlink channel -> band decoder for observed & manual cells.
function channelBand(f, ch) {
  if (!Number.isInteger(ch) || ch < 0) return '';
  if (f === 4) {
    const lte = [
      [0,599,'B1 · 2100 MHz'],[1200,1949,'B3 · 1800 MHz'],[2400,2649,'B5 · 850 MHz'],
      [2750,3449,'B7 · 2600 MHz'],[3450,3799,'B8 · 900 MHz'],[6150,6449,'B20 · 800 MHz'],
      [9210,9659,'B28 · 700 MHz'],[37750,38249,'B38 · 2600 TDD'],[38650,39649,'B40 · 2300 TDD'],
      [39650,41589,'B41 · 2500 TDD'],[41590,43589,'B42 · 3500 TDD']
    ];
    const hit = lte.find(([lo,hi]) => ch >= lo && ch <= hi);
    return hit ? hit[2] : '';
  }
  if (f === 5) {
    const nr = [
      [422000,434000,'n1 · 2100 MHz'],[361000,376000,'n3 · 1800 MHz'],[524000,538000,'n7 · 2600 MHz'],
      [185000,192000,'n8 · 900 MHz'],[158200,164200,'n20 · 800 MHz'],[151600,160600,'n28 · 700 MHz'],
      [514000,524000,'n38 · 2600 TDD'],[460000,480000,'n40 · 2300 TDD'],[499200,537999,'n41 · 2500 TDD'],
      [620000,653333,'n78 · 3500 MHz'],[653334,680000,'n77 · 3800 MHz'],[693334,733333,'n79 · 4700 MHz']
    ];
    const hit = nr.find(([lo,hi]) => ch >= lo && ch <= hi);
    return hit ? hit[2] : '';
  }
  return '';
}

function radioSample(x = {}) {
  const ranges = {sinr: [-60, 80], rsrp: [-170, -20], rsrq: [-60, 20], rssi: [-170, 0]};
  const r = {band: clean(x.band), pci: counter(x.pci) ? x.pci : null};
  for (const key in ranges)
    r[key] = valid(x[key], ...ranges[key]) ? x[key] : null;
  return r;
}

// Do not store raw RPC responses, operator names, SIMs or addresses in history.
function sample(s, prev, now, clock) {
  const w = s.wan, sys = s.system || {};
  const p = {now, clock, device: clean(w.device), up: w.up, uptime: w.uptime,
    lte: radioSample(s.lte || {}), nr: radioSample(s.nr || {}),
    rx: w.rx_bytes, tx: w.tx_bytes, total: sys.cpu_total, idle: sys.cpu_idle};
  if (!prev) return p;
  const dt = (clock - prev.clock) / 1000;
  // Missed polls, browser suspend, clock jumps and counter resets break the line.
  if (dt < 1 || dt > 30 || now <= prev.now || Math.abs(now - prev.now - dt * 1000) > 2000) return p;
  p.adjacent = true;
  function delta(k) {
    return counter(p[k]) && counter(prev[k]) && p[k] >= prev[k] ? p[k] - prev[k] : null;
  }
  const total = delta('total'), idle = delta('idle');
  if (total > 0 && idle !== null && idle <= total) p.cpu = 100 * (1 - idle / total);
  if (p.up !== true || prev.up !== true || p.device === missing || p.device !== prev.device ||
      delta('uptime') === null || Math.abs(delta('uptime') - dt) > 3) return p;
  for (const key of ['rx','tx']) {
    const bytes = delta(key);
    if (bytes !== null) {
      p[key + 'Delta'] = bytes;
      p[key + 'Rate'] = bytes * 8 / (dt * 1e6);
    }
  }
  return p;
}

function placement(samples, radio, start) {
  const recent = [];
  for (let i = samples.length - 1; i >= 0 && recent.length < windowSize; i--) {
    const p = samples[i], v = p[radio];
    if (p.clock < start || !signals.every(k => Number.isFinite(v[k]))) break;
    if (recent.length && (recent[0].band !== v.band || recent[0].pci !== v.pci)) break;
    recent.push(v);
    if (!p.adjacent) break;
  }
  const out = {radio, count: recent.length};
  if (out.count) {
    const mean = fn => recent.reduce((sum, x) => sum + fn(x), 0) / recent.length;
    for (const key of signals) out[key] = mean(x => x[key]);
    if (out.count >= 3) out.spread = Math.sqrt(mean(x => (x.sinr - out.sinr) ** 2));
  }
  return out;
}

function csv(samples) {
  const columns = ['utc','wan_up','rx_mbps','tx_mbps','rx_delta_bytes','tx_delta_bytes','cpu_pct'];
  for (const key of ['lte','nr']) columns.push(key + '_sinr_db', key + '_rsrp_dbm', key + '_rsrq_db');
  return [columns.join(','), ...samples.map(p => {
    const values = [p.up === true ? 1 : p.up === false ? 0 : null,
      p.rxRate, p.txRate, p.rxDelta, p.txDelta, p.cpu,
      ...signals.map(k => p.lte[k]), ...signals.map(k => p.nr[k])];
    return [new Date(p.now).toISOString(), ...values.map(v => Number.isFinite(v) ? v : '')].join(',');
  })].join('\r\n') + '\r\n';
}

// Offline only. Accept complete inline MIPC ECELL or CAINFO indications, never requests,
// command responses, arbitrary logs or external/indirect data references.
const captureLimit = 1024 * 1024;
function decodeEcell(buffer) {
  const view = new DataView(buffer), frames = [], aliases = new Map();
  const u16 = i => view.getUint16(i,true), u32 = i => view.getUint32(i,true);
  const requireField = ok => { if (!ok) throw new Error('ECELL'); };
  requireField(view.byteLength > 0 && view.byteLength <= captureLimit);
  for (let start=0; start<view.byteLength;) {
    requireField(frames.length<128 && start+16<=view.byteLength);
    const kind=u16(start+10);
    requireField((kind===0x4410 || kind===0x440b) && kind===u16(10));
    const end=start+16+u16(start+14), fields=new Map();
    requireField(end<=view.byteLength && end%8===0);
    for (let i=start+16; i<end;) {
      const tag=u16(i)&0x7fff, length=u16(i+2);
      const stride=Math.ceil((length+4)/8)*8;
      requireField(length>0 && i+stride<=end && !fields.has(tag));
      fields.set(tag,{offset:i+4,length});
      i+=stride;
    }
    // A tag has meaning only within its message. CAINFO describes component
    // carriers, not neighbour identities. Keep the two file formats separate.
    if (kind===0x440b) {
      requireField([...fields.keys()].every(tag=>tag>=0x100 && tag<=0x107));
      const carriers={};
      let total=0;
      for (const [i,rat] of ['lte','lteUp','nr','nrUp'].entries()) {
        const count=fields.get(0x100+i), list=fields.get(0x104+i);
        if (!count && !list) continue;
        requireField(count?.length===1);
        const n=view.getUint8(count.offset);
        total+=n;
        requireField(total<=64 && n*24===(list?.length||0));
        if (i%2) continue;
        const rows=carriers[rat]=[];
        for (let k=0;k<n;k++) {
          const p=list.offset+24*k, band=u16(p+8), pci=u16(p+10), channel=u32(p+12);
          requireField(band>0 && band<1000 && pci<=(i?1007:503) && channel<=(i?3279165:262143));
          rows.push({band:(i?'n':'B')+band,pci,channel});
        }
      }
      requireField(carriers.lte || carriers.nr);
      frames.push({carriers});
      start=end;
      continue;
    }
    const frame={};
    // Retain only the count for UMTS. Its PSC is not an LTE/NR PCI.
    if (fields.has(0x102) || fields.has(0x103)) {
      const count=fields.get(0x102);
      requireField(count?.length===4);
      const n=u32(count.offset);
      requireField(n<=20 && n*156===(fields.get(0x103)?.length||0));
      frame.umts=n;
    }
    for (const [rat,tag,width,channelAt,bandAt] of [['lte',0x106,180,12,52],['nr',0x10a,184,20,56]]) {
      const count=fields.get(tag), list=fields.get(tag+1), nr=rat==='nr';
      if (!count && !list) continue;
      requireField(count && count.length===4);
      const n=u32(count.offset);
      requireField(n<=20 && n*width===(list?.length || 0));
      const cells=frame[rat]=[];
      for (let k=0;k<n;k++) {
        const p=list.offset+k*width;
        const channel=u32(p+channelAt), pci=u32(p+16), band=u32(p+bandAt);
        requireField(channel<=(nr?3279165:262143) && pci<=(nr?1007:503));
        // Identity stays inside this call. Keep both 32-bit words of an NR CID.
        const plmn=String.fromCharCode(...new Uint8Array(buffer,p+1,7)).replace(/\0+$/,'');
        const lo=u32(p+8), hi=nr?u32(p+12):0;
        let alias=null;
        if (/^[0-9]{5,6}$/.test(plmn) && (lo || hi) && !(lo===0xffffffff && (!nr || hi===0xffffffff))) {
          const key=[rat,plmn,hi,lo].join('/');
          if (!aliases.has(key)) aliases.set(key,'C'+String(aliases.size+1).padStart(2,'0'));
          alias=aliases.get(key);
        }
        cells.push({alias,channel,pci,state:view.getUint8(p),
          band:band>0 && band<1000 ? (nr?'n':'B')+band : null});
      }
    }
    const total=(frame.lte?.length||0)+(frame.nr?.length||0);
    requireField((frame.lte || frame.nr || frame.umts!=null) && total+(frame.umts||0)<=20 && !fields.has(0x10c));
    frames.push(frame);
    start=end;
  }
  return frames;
}

// A PCI, an unidentified serving cell, or a gap cannot establish a change.
function captureSummary(frames) {
  const seen=new Map(), changes=[], serving=[];
  for (const [i,f] of frames.entries()) {
    const row={};
    for (const key of ['lte','nr']) {
      const cells=f[key]||[], active=cells.filter(c=>c.state===1);
      for (const alias of new Set(cells.map(c=>c.alias).filter(Boolean)))
        seen.set(alias,(seen.get(alias)||0)+1);
      const before=serving[i-1]?.[key]?.alias;
      const alias=active.length===1 ? active[0].alias : null;
      const changed=Boolean(before && alias && before!==alias);
      if (changed && changes.at(-1)!==i) changes.push(i);
      row[key]={alias,changed,multiple:active.length>1};
    }
    serving.push(row);
  }
  return {seen,changes,serving};
}

const placesKey = 'ultrawrt.places.v1';
function readPlaces() {
  try {
    const raw = localStorage.getItem(placesKey);
    if (!raw || raw.length > 4096) return [];
    const list = JSON.parse(raw);
    if (!Array.isArray(list)) return [];
    return list.filter(x => x && typeof x.name === 'string' && x.name.length <= 32 &&
      ['lte','nr'].includes(x.radio) && Number.isInteger(x.count) && valid(x.count,3,windowSize) &&
      valid(x.spread,0,80) && signals.every(k => Number.isFinite(radioSample(x)[k]))).slice(0, 12);
  } catch (e) { return []; }
}

const css = `
.uw {
  --paper:#fff; --elev:#f8fafc; --base:#eef3f7; --ink:#102334; --muted:#516477; --rule:#d4dfe8;
  --teal:#087662; --wash:#ddf3ea; --blue:#2257ae; --amber:#9a4a0c;
  --good:#15803d; --good-bg:#dcfce7; --warn:#b45309; --warn-bg:#fef3c7; --bad:#b91c1c; --bad-bg:#fee2e2;
  --shadow:0 1px 2px rgba(16,35,52,.05), 0 6px 18px rgba(16,35,52,.04);
  container-type:inline-size; color-scheme:light; padding:clamp(12px,2vw,24px);
  font:14px/1.45 system-ui,sans-serif; font-variant-numeric:tabular-nums;
  color:var(--ink); background:var(--base); overflow-wrap:anywhere; border-radius:16px;
}
.uw.uw-dark {
  --paper:#162734; --elev:#1c3141; --base:#0d1b26; --ink:#f3f6fc; --muted:#adc1cf; --rule:#324c5d;
  --teal:#6bedd2; --wash:#164238; --blue:#9bc1ff; --amber:#ffc187;
  --good:#4ade80; --good-bg:#143824; --warn:#fbbf24; --warn-bg:#3b2a10; --bad:#f87171; --bad-bg:#3d1a1e;
  --shadow:0 2px 10px rgba(0,0,0,.28); color-scheme:dark;
}
.uw.uw-simple .uw-expert-only { display:none !important }
.uw.uw-simple .uw-nav button:is([data-tab="tune"],[data-tab="lan"],[data-tab="stats"],[data-tab="captures"]) { display:none !important }
.uw *, .uw *::before, .uw *::after { min-width:0; box-sizing:border-box }
.uw :is(p,h2,h3,strong,button,input,select,a,nav) {
  font:inherit; margin:0; padding:0; color:inherit; line-height:inherit; text-shadow:none;
  border:0; background:none; box-shadow:none; letter-spacing:normal; text-transform:none;
}
.uw :is(button,input,select,a) {
  width:auto; height:auto; max-width:100%; cursor:pointer; min-height:40px;
  display:inline-flex; align-items:center; justify-content:center; gap:6px; white-space:normal;
  border:1px solid var(--rule); border-radius:10px; padding:8px 13px; background:var(--paper);
  font-weight:600; text-decoration:none; color:var(--ink); font-size:13px;
}
.uw input { cursor:text; font-size:16px; font-weight:400; width:100%; background:var(--elev) }
.uw input::placeholder { color:var(--muted); opacity:1 }
.uw select { appearance:auto; padding-inline:8px }
.uw :is(button,a):hover { border-color:var(--teal); background:var(--wash); color:var(--teal) }
.uw :is(button,input,select,a):focus-visible { outline:3px solid var(--blue); outline-offset:2px }
.uw button:disabled { opacity:.55; cursor:default }
.uw button[aria-pressed=true] { background:var(--wash); color:var(--teal); border-color:currentColor }
.uw .uw-flex { display:flex; flex-wrap:wrap; align-items:center; gap:8px }
.uw .uw-split { justify-content:space-between }
.uw .uw-word { font-size:21px; font-weight:750; letter-spacing:-.8px }
.uw .uw-muted, .uw p { color:var(--muted); font-size:13px }
.uw .uw-top { margin-bottom:14px }
.uw .uw-nav {
  background:var(--paper); border:1px solid var(--rule); border-radius:12px;
  padding:4px; margin:0 0 14px; gap:4px; box-shadow:var(--shadow);
}
.uw .uw-nav button {
  flex:auto; border:none; padding:8px 10px; background:none; color:var(--muted);
  border-radius:8px; position:relative;
}
.uw .uw-nav button:hover, .uw .uw-nav button[aria-current=page] {
  background:var(--wash); color:var(--teal); box-shadow:inset 0 -2px var(--teal);
}
.uw .uw-nav button[data-badge]::after {
  content:attr(data-badge); display:inline-flex; align-items:center; justify-content:center;
  min-width:18px; height:18px; padding:0 5px; border-radius:9px; font-size:11px; font-weight:750;
  background:var(--teal); color:var(--paper); margin-inline-start:2px;
}
.uw .uw-panel, .uw .uw-grid { display:grid; gap:14px; grid-template-columns:minmax(0,1fr) }
.uw .uw-block {
  border-radius:16px; background:var(--paper); border:1px solid var(--rule);
  box-shadow:var(--shadow); padding:clamp(14px,2.5cqi,22px); display:flex; flex-direction:column; gap:14px;
}
.uw .uw-hero-banner {
  border-radius:16px; border:1px solid var(--rule); box-shadow:var(--shadow);
  padding:clamp(16px,3cqi,24px); display:flex; flex-direction:column; gap:14px;
  background:linear-gradient(135deg,var(--wash) 0%,var(--paper) 65%);
}
.uw .uw-hero-banner.uw-state-warn { background:linear-gradient(135deg,var(--warn-bg) 0%,var(--paper) 65%) }
.uw .uw-hero-banner.uw-state-bad { background:linear-gradient(135deg,var(--bad-bg) 0%,var(--paper) 65%) }
.uw .uw-status-dot {
  width:11px; height:11px; border-radius:50%; background:var(--good); flex:none;
  box-shadow:0 0 0 4px var(--good-bg);
}
.uw .uw-state-warn .uw-status-dot { background:var(--warn); box-shadow:0 0 0 4px var(--warn-bg) }
.uw .uw-state-bad .uw-status-dot { background:var(--bad); box-shadow:0 0 0 4px var(--bad-bg) }
.uw .uw-sigbars { display:inline-flex; align-items:flex-end; gap:3px; height:22px }
.uw .uw-sigbars > span { width:4px; border-radius:2px; background:var(--rule) }
.uw .uw-sigbars > span:nth-child(1) { height:6px }
.uw .uw-sigbars > span:nth-child(2) { height:10px }
.uw .uw-sigbars > span:nth-child(3) { height:14px }
.uw .uw-sigbars > span:nth-child(4) { height:18px }
.uw .uw-sigbars > span:nth-child(5) { height:22px }
.uw .uw-sigbars > span.uw-lit { background:var(--teal) }
.uw .uw-state-warn .uw-sigbars > span.uw-lit { background:var(--warn) }
.uw .uw-state-bad .uw-sigbars > span.uw-lit { background:var(--bad) }
.uw .uw-mode-toggle {
  display:inline-flex; gap:3px; padding:3px; border-radius:10px; background:var(--paper); border:1px solid var(--rule);
}
.uw .uw-mode-toggle button { min-height:32px; padding:4px 10px; border:0; border-radius:7px; font-size:12px }
.uw .uw-sms-item {
  border:1px solid var(--rule); border-radius:12px; padding:12px 14px; background:var(--elev);
  display:flex; flex-direction:column; gap:8px;
}
.uw .uw-sms-unread { border-inline-start:4px solid var(--teal); background:var(--wash) }
.uw .uw-sms-body { color:var(--ink); font-size:14px; white-space:pre-wrap }
.uw .uw-locked { display:flex; flex-direction:column; gap:6px; border-radius:10px; padding:12px 14px; background:var(--warn-bg); border-inline-start:4px solid var(--warn) }
.uw .uw-locked strong { color:var(--warn) }
.uw .uw-locked code { align-self:flex-start; max-width:100%; padding:6px 10px; border-radius:7px; background:var(--paper); color:var(--ink); overflow-wrap:anywhere; user-select:all }
.uw .uw-privacy-notice {
  border-radius:10px; padding:10px 12px; background:var(--elev); border:1px dashed var(--rule);
  color:var(--muted); font-size:12px;
}
.uw h2 { font-size:20px; line-height:1.2; font-weight:700; letter-spacing:-.45px }
.uw h3 { font-size:15px; font-weight:700 }
.uw .uw-digest { overflow-wrap:anywhere; user-select:all; font:13px monospace }
.uw .uw-row { border-top:1px solid var(--rule); padding:9px 0; font-size:13px; gap:4px 10px }
.uw .uw-row:last-child { padding-bottom:0 }
.uw .uw-row > :last-child { font-weight:600; margin-inline-start:auto }
.uw .uw-metrics { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(110px,100%),1fr)); gap:14px }
.uw .uw-number { margin-top:2px; font-size:19px; font-weight:650; display:block; letter-spacing:-.5px }
.uw .uw-teal { color:var(--teal) }
.uw .uw-blue { color:var(--blue) }
.uw .uw-warn { color:var(--amber) }
.uw .uw-hero { font-weight:650; font-size:clamp(20px,4cqi,30px); line-height:1.2; letter-spacing:-.7px }
.uw .uw-chart { width:100%; display:block; height:104px; overflow:visible; color:var(--muted) }
.uw .uw-plot { margin-block:auto }
.uw .uw-bar { height:7px; background:var(--rule); border-radius:5px; overflow:hidden; margin-top:7px }
.uw .uw-bar > div { background:var(--teal); height:100% }
.uw .uw-stamp { margin-bottom:14px }
.uw .uw-foot { margin-top:14px }
.uw .uw-choices a { justify-content:space-between; text-align:left }
.uw .uw-choices { display:grid; gap:8px }
.uw .uw-bands { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(68px,100%),1fr)); gap:8px }
.uw .uw-bands button { padding:10px 4px; font-variant-numeric:tabular-nums }
.uw .uw-bands + .uw-flex { margin-top:auto }
.uw .uw-badge { color:var(--teal); background:var(--wash); font-weight:650; padding:5px 11px; border-radius:20px; font-size:12px }
.uw .uw-summary { font-size:16px; font-weight:600; line-height:1.6 }
.uw .uw-stacked.uw-choices { grid-template-columns:minmax(0,1fr) }
.uw .uw-cellbody { width:100%; text-align:left }
.uw .uw-cellbody strong { font-weight:700; font-size:16px }
.uw .uw-submit { color:var(--paper); background:var(--teal); border-color:var(--teal) }
.uw [hidden] { display:none !important }
.uw .uw-rf { --accent:var(--teal); --tint:var(--wash); gap:10px }
.uw .uw-nr { --accent:var(--blue); --tint:#eaf2ff }
.uw.uw-dark .uw-nr { --tint:#1e3956 }
.uw .uw-rf h3 { color:var(--accent); font-size:18px }
.uw .uw-rf .uw-observation { padding:12px 14px; display:grid; gap:8px; border-top:1px solid var(--rule) }
.uw .uw-rf .uw-serving { border:0; box-shadow:inset 4px 0 var(--accent); border-radius:9px; background:var(--tint) }
.uw .uw-rf strong { font-weight:720; font-size:16px }
.uw .uw-rf .uw-badge { background:var(--paper); color:var(--accent) }
.uw .uw-freq { font-weight:750; font-size:16px; color:var(--accent) }
.uw .uw-rf .uw-bar { height:5px; margin:0 }
.uw .uw-rf .uw-bar > div { background:var(--accent) }
.uw .uw-cap { gap:12px; padding-block:18px }
.uw .uw-cap .uw-hero { font-size:clamp(21px,3cqi,26px) }
.uw .uw-cap button, .uw .uw-tools button { min-height:36px; padding:6px 11px }
.uw .uw-marker { border-radius:6px; font-size:12px; padding:4px 9px; font-weight:650; background:var(--base) }
.uw .uw-tools { gap:6px }
.uw .uw-track { display:grid; grid-template-columns:auto minmax(0,1fr); gap:7px; align-items:end }
.uw .uw-scale, .uw .uw-track button > span { display:grid; grid-template-rows:18px 26px 26px; align-items:center; gap:3px; font-size:12px; font-weight:650 }
.uw .uw-scale { padding-block:5px }
.uw .uw-slots { display:grid; grid-auto-flow:column; grid-auto-columns:minmax(48px,1fr); overflow-x:auto; gap:4px; padding:3px; scrollbar-width:thin }
.uw .uw-track button { display:grid; justify-content:stretch; font-size:12px; width:100%; padding:4px; border-color:transparent; color:var(--muted); background:transparent }
.uw .uw-track button:hover { border-color:var(--muted) }
.uw .uw-track [aria-current=step] { border-color:var(--ink); box-shadow:0 0 0 1px var(--ink); color:var(--ink) }
.uw .uw-dot { border-radius:4px; display:block; line-height:26px; background:var(--tint); color:var(--accent); text-align:center }
.uw .uw-switch { background:var(--accent); color:var(--paper) }
.uw .uw-gap { background:var(--base); color:var(--muted) }
.uw .uw-label { font-size:12px; color:var(--muted); font-weight:600 }
.uw .uw-key { display:flex; gap:7px; align-items:center; color:var(--accent) }
.uw .uw-key:before { content:""; width:9px; height:9px; border-radius:2px; background:currentColor }
.uw .uw-tools [aria-pressed=true] { background:var(--ink); color:var(--paper) }
.uw .uw-rf .uw-observation:last-child:not(.uw-serving) { padding-bottom:0 }
.uw .uw-reception { display:grid; grid-template-columns:minmax(35px,1fr) auto; gap:12px; align-items:center }
.uw .uw-reception .uw-bar { height:7px }
.uw .uw-rf .uw-reception strong { font-size:14px }
.uw .uw-shield-mark { display:flex; align-items:center; gap:12px }
.uw .uw-shield-mark svg { flex:none; color:var(--muted) }
.uw .uw-shield-mark svg.uw-on { color:var(--teal) }
.uw .uw-shield-profiles { display:grid; gap:8px; grid-template-columns:repeat(auto-fit,minmax(min(148px,100%),1fr)) }
.uw .uw-shield-profiles button { display:grid; text-align:start; justify-content:stretch; padding:12px; gap:4px }
.uw .uw-shield-profiles button span { font-size:12px; font-weight:450 }
.uw .uw-shield-profiles button strong { display:block; font-size:14px; font-weight:700; margin-bottom:4px }
.uw .uw-shield-profiles button[aria-pressed=true] strong::after { content:" ✓" }
.uw .uw-shield-switches button::before { content:""; border:1px solid var(--muted); border-radius:4px; width:14px; line-height:14px; height:14px }
.uw .uw-shield-switches button[aria-pressed=true]::before { content:"✓"; background:var(--teal); border-color:var(--teal); color:var(--paper) }
.uw .uw-shield-domains { display:grid; gap:6px; font-size:13px; font-weight:600; color:var(--ink); margin:0 }
.uw .uw-shield-domains textarea {
  background:var(--elev); border:1px solid var(--rule); border-radius:10px; resize:vertical; width:100%;
  padding:10px; color:var(--ink); min-height:84px; font:14px/1.45 monospace; margin:0;
}
.uw .uw-shield-domains textarea:focus-visible { outline:3px solid var(--blue); outline-offset:2px }
.uw .uw-shield-domains textarea[aria-invalid=true] { border-color:var(--bad) }
.uw .uw-shield-chart { display:flex; align-items:flex-end; height:104px; gap:3px; border-bottom:1px solid var(--rule) }
.uw .uw-shield-chart > span { flex:1; background:var(--teal); border-radius:3px 3px 0 0 }
@container (max-width:440px) {
  .uw .uw-cap { gap:10px; padding:12px }
  .uw .uw-tools button { padding-inline:8px }
  .uw .uw-rf .uw-observation { padding:10px }
  .uw .uw-track { gap:2px }
  .uw .uw-top { margin-bottom:9px }
  .uw .uw-nav { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:0; margin-bottom:10px }
  .uw .uw-nav button { padding:4px 2px; font-size:12px }
  .uw .uw-slots { grid-auto-columns:minmax(41px,1fr); gap:2px }
  .uw .uw-track button { padding-inline:1px }
  .uw .uw-cap .uw-tools { gap:4px }
  .uw .uw-cap .uw-tools button { padding-inline:6px; font-size:12px; min-height:40px }
}
.uw p:empty { display:none }
@container (min-width:640px) {
  .uw .uw-grid { grid-template-columns:repeat(2,minmax(0,1fr)) }
  .uw .uw-overview { grid-template-columns:minmax(0,4fr) minmax(0,5fr) }
  .uw .uw-stamp { gap:16px }
  .uw .uw-choices { grid-template-columns:repeat(2,minmax(0,1fr)) }
}
@media (prefers-reduced-motion:no-preference) {
  .uw button, .uw a { transition:background-color .14s, color .14s }
}
`;

// Use explicit text nodes even for strings from the modem or browser storage.
function node(tag, attrs, ...content) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) el.setAttribute(key, value);
  for (const x of content) {
    if (x != null) el.appendChild(typeof x === 'object' ? x : document.createTextNode(String(x)));
  }
  return el;
}
const box = (name, ...children) => node('div', {'class':'uw-' + name}, ...children);
const line = (...children) => box('flex uw-split', ...children);
const grid = (...children) => box('grid', ...children);
const note = text => node('p', {}, text);
const title = text => node('h3', {}, text);
const block = (caption, ...content) => node('section', {'class':'uw-block'}, title(caption), ...content);
const expertBlock = (caption, ...content) => node('section', {'class':'uw-block uw-expert-only'}, title(caption), ...content);
const rows = entries => box('rows', ...entries.map(([key, value]) =>
  box('row uw-flex uw-split', box('muted', key), box('value', value ?? missing))));
function action(label, handler, attrs = {}) {
  const button = node('button', {type:'button', ...attrs}, label);
  button.addEventListener('click', handler);
  return button;
}
function svg(tag, attrs) {
  const el = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [key, value] of Object.entries(attrs)) el.setAttribute(key, value);
  return el;
}
function logo() {
  const icon = svg('svg', {width:29, height:29, viewBox:'0 0 29 29', 'aria-hidden':true});
  icon.appendChild(svg('path', {d:'M4 8v8a8 8 0 0 0 16 0V4M12 6v10M27 2v13',
    fill:'none',stroke:'var(--teal)','stroke-width':3.6,'stroke-linecap':'round'}));
  return icon;
}

return view.extend({
  load() { return L.resolveDefault(ui.menu.load(), {}); },
  render(menu) {
    const lang = ultraLang(document.documentElement.lang), t = lang.t;
    const page = box('page'), panel = box('panel'), status = box('muted');
    page.setAttribute('class','uw');
    const theme = action('', () => { dark = !dark; header(); });
    const language = node('select', {'aria-label':'Langue / Language'},
      node('option', {value:'fr'}, 'Français'), node('option', {value:'en'}, 'English'));
    language.value = lang.code;
    language.addEventListener('change', () => { lang.set(language.value); header(); paint(); });
    const nav = node('nav', {'class':'uw-flex uw-nav'});
    const foot = node('p',{'class':'uw-foot'});
    status.setAttribute('role','status');
    const refresh = action('', () => read(true));
    const auto = action('', () => {
      live = !live;
      previous = null;
      header();
      if (live) read(false);
    });
    const brand = box('flex', logo(), node('h2',{'class':'uw-word'},'UltraWRT'), box('muted','AW1000 Ultra'));
    const controls = box('flex', language, theme);
    const readUiMode = () => { try { return localStorage.getItem('ultrawrt.mode') === 'expert' ? 'expert' : 'simple'; } catch (e) { return 'simple'; } };
    const saveUiMode = m => { try { localStorage.setItem('ultrawrt.mode', m); } catch (e) {} };
    let uiMode = readUiMode();
    const modeSimpleBtn = action('', () => { uiMode = 'simple'; saveUiMode('simple'); if (['tune','lan','stats','captures'].includes(tab)) tab = 'home'; header(); paint(); }, {id:'uw-mode-simple'});
    const modeExpertBtn = action('', () => { uiMode = 'expert'; saveUiMode('expert'); header(); paint(); }, {id:'uw-mode-expert'});
    const modeSwitch = box('mode-toggle', modeSimpleBtn, modeExpertBtn);
    const stamp = box('stamp uw-flex uw-split', status, box('flex', modeSwitch, auto, refresh));
    const tabs = ['home','mobile','tune','place','wifi','lan','stats','system','captures','sms','shield'];
    const buttons = tabs.map(id => action('', () => {
      if (tab==='sms' && id!==tab) forgetInbox();
      if (tab==='captures' && id!==tab) {resetCapture();previous=null;}
      if (tab==='shield' && id!==tab) { shield.data=null; shield.draft=null; shield.message=''; previous=null; }
      review=''; tab = id;
      header();
      if (id==='shield') return readShield();
      paint();
      if (!snapshot && !busy && live && tab!=='captures') read();
    }, {'data-tab':id}));
    nav.append(...buttons);
    page.append(node('style',{},css), box('top uw-flex uw-split',brand,controls), nav, stamp, panel, foot);
    const places = readPlaces(), history = [], drops = [];
    let tab = 'home', dark = window.matchMedia('(prefers-color-scheme: dark)').matches;
    let live = true, busy = false, failCount = 0, snapshot, latest, previous, lastRead = -Infinity;
    let radio = 'nr', start = 0, draft = '', feedback = '';
    let today = {}, month = {};
    const simulation = false;
    let editor='bands', selected=null, cellKey='', savedMask='', review='', outcome='', demoResult='', sending=false, wifiResult='';
    let persistApply=false, ratChoice=null, manualCell=false, manualRat=4, manualChan='', manualPci='', cakeKbit='', benchProbe='1.1.1.1';
    let peakScore=null, peakRsrp=null, peakSinr=null, basePci=null;
    let apnDraft='', roamDraft=null, dmzMode=null, dmzIpDraft='', schedModeDraft=null, schedHourDraft=null;
    let wifiSsidDraft='', wifiPassDraft='', wifiCountryDraft=null;
    const slots={data:null,loading:false,error:'',epoch:0};
    const shield = {data:null, draft:null, loading:false, sending:false, message:'', period:'hourly',lastRead:-Infinity};

    function header() {
      if (tab!=='system' || uiMode!=='expert') { slots.epoch++; slots.data=null; slots.error=''; }
      page.lang = lang.code;
      page.setAttribute('class', 'uw' + (dark ? ' uw-dark' : '') + (uiMode === 'simple' ? ' uw-simple' : ''));
      theme.textContent = dark ? t('Mode clair','Light mode') : t('Mode sombre','Dark mode');
      modeSimpleBtn.textContent = t('Mode Easy','Easy');
      modeSimpleBtn.setAttribute('aria-pressed', String(uiMode === 'simple'));
      modeExpertBtn.textContent = t('Mode Pro','Pro');
      modeExpertBtn.setAttribute('aria-pressed', String(uiMode === 'expert'));
      refresh.textContent = t('Actualiser','Refresh');
      auto.textContent = t('Suivi · 10 s','Live · 10 s');
      auto.setAttribute('aria-pressed', String(live));
      stamp.hidden = tab==='captures';
      nav.setAttribute('aria-label', t('Sections UltraWRT','UltraWRT sections'));
      const labels = [t('Vue d’ensemble','Overview'),t('Mobile','Mobile'),t('Radio','Radio'),t('Placement','Placement'),
        'Wi-Fi',t('Réseau local','LAN'),t('Statistiques','Statistics'),t('Système','System'),t('Captures','Captures'),'SMS','Shield'];
      const smsUsed = snapshot?.sms?.used;
      buttons.forEach((b,i) => {
        b.textContent = labels[i];
        b.setAttribute('aria-current', tab === tabs[i] ? 'page' : 'false');
        if (tabs[i] === 'sms' && counter(smsUsed) && smsUsed > 0) b.setAttribute('data-badge', String(smsUsed));
        else if (typeof b.removeAttribute === 'function') b.removeAttribute('data-badge');
      });
      foot.textContent = tab==='captures' ? t(
        'Les données sont effacées en quittant cet onglet. Aucun réglage radio ne dépend de cette capture.',
        'Capture data is cleared when leaving this tab. Radio settings are independent of this capture.') : t('Consultation locale. Essais radio sur autorisation distincte. Un tiret indique une donnée indisponible. Accès avancé selon les droits LuCI.',
        'Local monitoring. Radio trials require separate approval. A dash means data is unavailable. Advanced access depends on LuCI permissions.');
    }

    const fmt = (v, u = '', digits = 1) => Number.isFinite(v)
      ? v.toLocaleString(lang.locale,{maximumFractionDigits:digits}) + (u ? ' ' + u : '') : missing;
    const mb = v => counter(v) ? fmt(v / 1048576, t('Mio','MiB'),2) : missing;
    const time = p => new Date(p.now).toLocaleTimeString(lang.locale);
    const power = v => fmt(v,'dBm');
    const quality = x => !Number.isFinite(x) ? missing :
      x >= 20 ? t('Excellent','Excellent') : x >= 10 ? t('Bon','Good') :
      x >= 0 ? t('Moyen','Fair') : t('Faible','Poor');
    const duration = v => counter(v) ? Math.floor(v/3600) + ' h ' + Math.floor(v/60%60) + ' min' : missing;
    function metric(label,value,ratio,accent='') {
      const bar = valid(ratio,0,100) ? box('bar',node('div',{style:'width:'+ratio+'%'})) : null;
      return box('metric', box('muted',label),box('number '+accent,value),bar);
    }
    const radioName = key => key === 'nr' ? '5G NR' : '4G LTE';
    function technology(s) {
      const act = s.network.act;
      if (act === 13) return '5G NSA';
      if (act === 11) return t('5G SA possible','Possible 5G SA');
      if (act === 7) return (s.lte || {}).carriers > 1 ? '4G+ LTE' : '4G LTE';
      if (act === 2) return '3G';
      return s.network.tech === 'unknown' ? missing : clean(s.network.tech) === missing ? missing :
        t('Annonce du modem · ','Modem report · ') + clean(s.network.tech);
    }
    // Draw only existing measurements. No interpolation across gaps and no fixed scale for rates.
    function chart(label, unit, series, since = 0) {
      const points = history.slice(-60).filter(p=>p.clock >= since);
      const values = series.flatMap(get => points.map(get).filter(Number.isFinite));
      if (values.length < 2 || points.length < 2 || points[0].clock >= points.at(-1).clock)
        return note(t('En attente de plusieurs mesures pour tracer la courbe.',
          'Waiting for multiple readings to draw the chart.'));
      const low = unit === 'dB' ? Math.floor(Math.min(...values))-1 : 0;
      const high = Math.max(low + 1, Math.ceil(Math.max(...values)) + (unit === 'dB' ? 1 : 0));
      const plot = svg('svg', {'class':'uw-chart',viewBox:'0 0 400 100',preserveAspectRatio:'none',
        role:'img','aria-label':label+' · '+fmt(low,unit)+' – '+fmt(high,unit)});
      for (const y of [0,50,100]) plot.appendChild(svg('path',{d:'M0 '+y+'H400',stroke:'var(--rule)','stroke-dasharray':'4 4'}));
      series.forEach((get,i) => {
        let d = '', connected = false;
        for (const p of points) {
          const v = get(p);
          if (!Number.isFinite(v)) { connected = false; continue; }
          const x = 400*(p.clock-points[0].clock)/(points.at(-1).clock-points[0].clock);
          const y = 100*(high-v)/(high-low);
          d += (connected && p.adjacent ? 'L' : 'M') + x.toFixed(2)+' '+y.toFixed(2)+'h0';
          connected = true;
        }
        if (d) plot.appendChild(svg('path',{d,fill:'none',stroke:i?'var(--blue)':'var(--teal)',
          'stroke-dasharray':i?'6 4':'none','stroke-width':2.5,'stroke-linecap':'round',
          'vector-effect':'non-scaling-stroke'}));
      });
      return box('plot',box('muted',fmt(high,unit)), plot, box('muted',fmt(low,unit)),
        line(box('muted',time(points[0])),box('muted',time(points.at(-1)))));
    }
    function traffic() {
      const name = t('Débit moyen entre lectures','Average rate between readings');
      return block(name,box('metrics',
        metric(t('↓ Réception','↓ Download'),fmt(latest.rxRate,'Mb/s',3),null,'uw-teal'),
        metric(t('↑ Envoi','↑ Upload'),fmt(latest.txRate,'Mb/s',3),null,'uw-blue')),
        chart(name,'Mb/s',[p=>p.rxRate,p=>p.txRate]));
    }
    function hardware(sys, temps) {
      function used(all,free) {
        return counter(all) && all && counter(free) && free <= all ? (all-free)*100/all : null;
      }
      const ram = used(sys.memory_total,sys.memory_available);
      const storage = used(sys.storage_total,sys.storage_free);
      return block(t('Ressources','Resources'),box('metrics',
        metric('CPU',fmt(latest.cpu,'%'),latest.cpu),
        metric('RAM',fmt(ram,'%'),ram),
        metric(t('Stockage /overlay','Storage /overlay'),fmt(storage,'%'),storage),
        metric('SoC',fmt((temps || {}).soc_max, '°C')),
        metric(t('Durée de marche','Uptime'),duration(sys.uptime))));
    }
    function interfaces(sys) {
      const entries = Array.isArray(sys.interfaces) ? sys.interfaces.slice(0,32)
        .filter(n=>n && typeof n.name==='string').map(n=>[clean(n.name),
          n.up===true?t('Active','Up'):n.up===false?t('Inactive','Down'):missing]) : [];
      return block('Interfaces',rows([[t('Baux DHCP IPv4 actifs','Active DHCPv4 leases'),fmt(sys.clients)],
        ...(entries.length?entries:[[t('État des liens','Link status'),missing]])]));
    }
    function sigBars(score) {
      const lit = score == null ? 0 : score >= 80 ? 5 : score >= 62 ? 4 : score >= 44 ? 3 : score >= 25 ? 2 : 1;
      return box('sigbars', ...[1,2,3,4,5].map(n => node('span', {'class': n <= lit ? 'uw-lit' : ''})));
    }
    function consoleReady(kind) {
      const rt = snapshot?.radioTrial || {};
      return (rt.kind==='radio' || (kind ? rt.kind===kind : ['perf','rat','bands','cell'].includes(rt.kind))) &&
        typeof rt.window==='string' && /^[a-f0-9]{32}$/.test(rt.window) && !rt.state ? rt.window : '';
    }
    // One visible explanation wherever a console window is required.
    function lockedCard() {
      return node('div', {'class':'uw-locked', role:'note'},
        node('strong', {}, t('🔒 Réglages verrouillés','🔒 Settings locked')),
        node('span', {}, t('Ces réglages peuvent couper Internet. Pour les déverrouiller 2 minutes, lancez cette commande en SSH sur le modem, puis cliquez sur Actualiser :',
          'These settings can cut your Internet access. To unlock them for 2 minutes, run this command on the modem over SSH, then click Refresh:')),
        node('code', {}, 'ultra-mobile arm radio 1.1.1.1 --confirm'),
        node('span', {'class':'uw-muted'}, t('Une seule action par déverrouillage.','One action per unlock.')));
    }
    async function saveWifi(settings) {
      if (sending || !page.isConnected) return;
      sending = true; wifiResult = ''; paint();
      try {
        const set = rpc.declare({object:'ultra-radio',method:'wifi',params:['settings']});
        const res = await set(settings);
        wifiResult = res?.applied === true ? 'applied' : 'error';
        if (wifiResult === 'applied') wifiPassDraft = '';
      } catch (e) { wifiResult = 'lost'; }
      finally { sending = false; paint(); }
      if (wifiResult === 'applied') await read(false);
    }
    async function sendAction(prop) {
      const win = consoleReady();
      if (!win || sending || busy || !page.isConnected) return;
      if (prop.startsWith('sms-del:')) forgetInbox();
      sending = true; paint();
      try {
        const trial = rpc.declare({object:'ultra-radio',method:'trial',params:['proposal','window']});
        const res = await trial(prop, win);
        outcome = res?.queued === true ? 'queued' : 'error';
      } catch (e) { outcome = 'error'; }
      finally { sending = false; paint(); }
    }
    function overview(s,g,sys) {
      const connection = g[0][1];
      const primary = Number.isFinite(latest.nr.sinr)?'nr':'lte', r = latest[primary];
      const rname = radioName(primary);
      const score = signalScore(latest.lte, latest.nr);
      const simBad = s.modem?.sim !== 'READY';
      const wanUp = s.wan?.up === true;
      const stateCls = (simBad || !wanUp) ? 'uw-state-bad' : (score != null && score < 38) ? 'uw-state-warn' : '';
      const verdict = s.modem?.sim === 'NOT INSERTED' ? t('Carte SIM absente — insérez une SIM','SIM card missing — insert a SIM') :
        s.carrierCheck?.state==='personalization' ? t('Code opérateur demandé · voir Mobile','Carrier code requested · see Mobile') :
        simBad ? t('État SIM à vérifier dans Mobile','Check SIM status in Mobile') :
        !wanUp ? t('Données mobiles déconnectées','Mobile data disconnected') :
        score == null ? t('Connexion active — signal en cours d’évaluation','Connection active — measuring signal') :
        score >= 70 ? t('Connexion excellente — 4K et visio très fluides','Excellent connection — 4K and video calls ready') :
        score >= 42 ? t('Connexion stable — usage quotidien confortable','Stable connection — good for daily use') :
        t('Signal faible — essayez l’onglet Placement près d’une fenêtre','Weak signal — try the Placement tab near a window');
      const jump = (targetTab, lbl, id) => action(lbl, () => { tab = targetTab; review=''; header(); paint(); }, {id});
      const banner = node('section', {'class':'uw-hero-banner' + (stateCls ? ' ' + stateCls : ''), id:'uw-beginner-hero'},
        line(box('flex', node('span', {'class':'uw-status-dot'}), box('hero', verdict)),
          box('flex', sigBars(score), box('badge', technology(s)))),
        line(box('muted', clean(connection[2][1]) + (score != null ? ' · ' + t('Score signal ','Signal score ') + score + '/100' : '')),
          box('flex',
            s.wifi?.enabled === false ? jump('wifi', t('Activer le Wi-Fi','Enable Wi-Fi'), 'uw-jump-wifi') : null,
            jump('place', t('Optimiser le placement','Optimize placement'), 'uw-jump-place'),
            jump('sms', t('Lire les SMS','Read SMS') + (s.sms?.used ? ' ('+s.sms.used+')' : ''), 'uw-jump-sms'),
            jump('system', t('Profils & latence','Speed & latency'), 'uw-jump-sys'))));
      const hero = node('section',{'class':'uw-block'},line(title(t('Données mobiles','Mobile data')),
        box(s.wan.up===true?'teal':'warn',connection[0][1])),
        box('hero',connection[2][1]),line(box('value',technology(s)),box('muted',connection[3][1])),
        rows([connection[1],['SINR · '+rname,fmt(r.sinr,'dB')+' · '+quality(r.sinr)],
          ['RSRP · '+rname,power(r.rsrp)],[t('Durée WAN','WAN uptime'),duration(s.wan.uptime)]]),
        note(t('État de l’interface WAN. Accès Internet non testé.',
          'WAN interface status. Internet access untested.')));
      const extraOverview = grid(block(g[4][0],rows(g[4][1]),note(t('Compteurs de ','Counters for ')+latest.device)),interfaces(sys));
      extraOverview.setAttribute('class','uw-grid uw-expert-only');
      return [banner, box('grid uw-overview',hero,traffic()),hardware(sys,s.temps), extraOverview];
    }
    function links(items) {
      const choices = [];
      for (const [path,label] of items) {
        let route = menu;
        for (const part of ('admin/'+path).split('/')) {
          route = route && route.children && route.children[part];
          if (!route || !route.satisfied) break;
        }
        if (route && route.satisfied)
          choices.push(node('a',{id:'uw-link-'+path.replaceAll('/','-'),href:L.url('admin',path)},label,node('span',{'aria-hidden':true},'→')));
      }
      return block(t('LuCI classique','Classic LuCI'),choices.length ? box('choices',...choices) :
        note(t('Aucune page disponible avec ces droits ou cette image.',
          'No pages available with these permissions or this image.')));
    }
    // Captures never participate in live telemetry, CSV, placement or trials.
    const exampleCapture = null;
    let captures=[], overviewData=null, servingOnly=false, frameIndex=0, captureState='', generation=0;
    function resetCapture() {
      generation++;
      captures=[]; overviewData=null; servingOnly=false; frameIndex=0; captureState='';
    }
    async function loadCapture(file) {
      resetCapture();
      const captureGeneration=generation;
      try {
        if (file && (!file.size || file.size>captureLimit)) throw Error();
        const bytes=file ? await file.arrayBuffer() : exampleCapture();
        if (captureGeneration!==generation) return;
        captures=decodeEcell(bytes);
        overviewData=captureSummary(captures);
        captureState=file?'file':'example';
      } catch (e) {
        if (captureGeneration===generation) captureState='error';
      }
      if (captureGeneration===generation && tab==='captures') paint();
    }
    function captureView() {
      const current=captures[frameIndex], ca=current?.carriers;
      const choose=node('input',{type:'file',accept:'.bin,.mipc',id:'uw-capture-file',hidden:'hidden'});
      choose.addEventListener('change',()=>{if (choose.files[0]) loadCapture(choose.files[0]);});
      const open=action(t('Ouvrir une capture','Open capture'),()=>choose.click(),{id:'uw-open',class:'uw-submit',title:t('ECELL ou CAINFO · 1 Mio maximum','ECELL or CAINFO · Up to 1 MiB')});
      const clear=action(t('Effacer','Clear'),()=>{resetCapture();paint();},{id:'uw-clear'});
      const sampleButton=exampleCapture ? action(t('Voir l’exemple','Show example'),()=>loadCapture(null),{id:'uw-example'}) : null;
      const intro=box('block uw-cap',
        line(box('flex',box('hero',ca?t('Porteuses 4G et 5G','4G and 5G carriers'):t('Cellules 4G et 5G','4G and 5G cells')),
            current?box('marker '+(captureState==='example'?'uw-warn':'uw-teal'),
              captureState==='example'?t('Exemple fictif','Synthetic example'):t('Fichier importé','Imported file')):null),
          box('flex',choose,open,captureState!=='example'?sampleButton:null,captureState?clear:null)));
      if (!current) return [intro,block(t('Lecture locale','Local viewer'),
        node('p',{role:'status'},captureState==='error'?
          t('Capture refusée. Vérifiez le format, les longueurs et les limites du fichier.',
            'Capture rejected. Check the format, lengths and file limits.'):
          t('Aucune capture chargée.','No capture loaded.')),
        note(t('Choisissez un fichier MIPC de notifications ECELL 0x4410 ou CAINFO 0x440B. Un seul format par fichier, 1 Mio et 128 notifications maximum.',
          'Choose a MIPC file of ECELL 0x4410 or CAINFO 0x440B notifications. One format per file, up to 1 MiB and 128 notifications.')))];
      const {seen,serving,changes}=overviewData;
      const go=i=>{if (captures[i]) {frameIndex=i;paint();}};
      function step(delta,label,id) {
        const button=action(label,()=>go(frameIndex+delta),{id,
          'aria-label':delta<0?t('Notification précédente','Previous notification'):t('Notification suivante','Next notification')});
        button.disabled=!captures[frameIndex+delta];
        return button;
      }
      const rats=['lte','nr'];
      const next=changes.find(i=>i>frameIndex)??changes[0];
      const move=changes.length && (next!==frameIndex) ? action(
        t('Changement','Change')+' →',()=>go(next),{id:'uw-change',title:t('Rejoindre la notification ','Go to notification ')+(next+1)}):null;
      intro.appendChild(line(box('flex',node('span',{role:'status',class:'uw-summary'},
          'Notification '+(frameIndex+1)+' / '+captures.length),
          box('muted',ca?'CAINFO · 0x440B':'ECELL · 0x4410')),
        box('flex uw-tools',move,step(-1,t('← Préc.','← Prev'),'uw-prev'),step(1,t('Suiv. →','Next →'),'uw-next'))));
      const hasRadio=captures.some(f=>f.lte?.length || f.nr?.length);
      if (captures.length>1 && (hasRadio || ca)) {
        const desc=ca?t('Nombre de porteuses descendantes','Downlink carrier counts'):
          t('Cellule de desserte par notification','Serving cell by notification');
        const labels=box('scale',box('muted',t('N°','No.')),...rats.map(k=>box('key uw-rf uw-'+k,k==='lte'?'4G':'5G')));
        const track=box('slots',...captures.map((f,i)=>{
          const description=['Notification '+(i+1)];
          const chips=rats.map(k=>{
            const info=serving[i][k], value=ca?f.carriers[k]?.length:info.multiple?'×':info.alias;
            description.push(radioName(k)+' '+(value==='×'?t('plusieurs','multiple'):value??missing)
              +(info.changed?t(' · changement',' · change'):''));
            return node('span',{class:'uw-dot uw-rf uw-'+k+(info.changed?' uw-switch':value==null?' uw-gap':'')},value??missing);
          });
          const label=description.join(' · ');
          return action(node('span',{},String(i+1),...chips),()=>go(i),
            {id:'uw-jump-'+i,'aria-current':i===frameIndex?'step':'false','aria-label':label,title:label});
        }));
        intro.append(box('track',labels,track),line(box('muted',desc),
          ca?null:box('muted',t('Changements en couleur pleine','Changes in solid colour'))));
      }
      const cards=rats.map(k=>{
        const nr=k==='nr', rows=(ca||current)[k];
        const show=ca||!servingOnly?rows:rows?.filter(c=>c.state===1);
        const count=rows && (show.length===rows.length ? rows.length : show.length+' / '+rows.length);
        const unit=ca ? t('en réception','downlink') : rows?.length===1?t('cellule','cell'):t('cellules','cells');
        const head=line(title(radioName(k)),box('muted',rows ? count+' '+unit : missing));
        const family=(...items)=>box('block uw-rf uw-'+k,head,...items);
        if (!rows?.length) return family(note(rows?t('Liste vide','Empty list'):t('Aucune entrée dans cette notification.','No entries in this notification.')));
        if (!show.length) return family(note(t('Aucune desserte signalée','No serving cell reported')));
        const info=serving[frameIndex][k];
        return family(info.multiple?box('warn',t('Plusieurs dessertes signalées','Multiple serving cells reported')):
          info.changed?box('key',t('Desserte modifiée · ','Serving cell changed · ')+serving[frameIndex-1][k].alias+' → '+info.alias):null,
          ...[...show].sort((a,b)=>Number(b.state===1)-Number(a.state===1)).map(c=>{
            const role=c.state===1?t('Desserte','Serving'):c.state===0?t('Voisine probable','Likely neighbour'):t('État ','State ')+c.state;
            const ambiguous=rows.some(other=>other!==c && other.channel===c.channel && other.pci===c.pci);
            const times=seen.get(c.alias);
            return box('observation'+(c.state===1?' uw-serving':''),
              line(box('flex',node('strong',{},'PCI '+c.pci),ca?null:box(c.state===1?'badge':'muted',role)),
                box('freq',c.band||t('Bande inconnue','Unknown band'))),
              line(box('muted',(nr?'NR-ARFCN ':'EARFCN ')+c.channel),
                ca?null:box('label',c.alias?(c.alias+' · '+t('Présence ','Seen ')+times+' / '+captures.length):t('Identité inconnue','Unknown identity'))),
              ambiguous?box('warn',t('Canal et PCI partagés','Shared channel and PCI')):null);
          }));
      });
      const umts=current.umts!=null?box('block uw-cap',
        title(current.umts && !current.lte?.length && !current.nr?.length ?
          t('3G UMTS uniquement','3G UMTS only'):t('Relevé 3G UMTS','3G UMTS report')),
        note(t('Entrées UMTS dans cette notification · ','UMTS entries in this notification · ')+current.umts+
          t('. Le PSC 3G ne fournit pas de PCI 4G ou 5G. La couverture reste indéterminée.',
            '. A 3G PSC does not provide a 4G or 5G PCI. Coverage remains unknown.'))):null;
      const filter=only=>action(only?t('Dessertes','Serving'):t('Toutes','All'),()=>{
        servingOnly=only;paint();
      },{id:only?'uw-only-serving':'uw-all','aria-pressed':String(only===servingOnly)});
      return [intro,umts,
        ca?note(t('Lecture expérimentale des porteuses descendantes. Aucun identifiant de cellule ou voisinage n’est fourni.',
          'Experimental downlink carrier decoding. Cell identities and neighbours are unavailable.')):
          hasRadio?line(box('summary',t('Cellules observées','Observed cells')),box('flex uw-tools',filter(false),filter(true))):null,
        grid(...cards),
        hasRadio?note(t('C01, C02… sont des repères locaux. La présence compte les notifications où la cellule apparaît. Un tiret indique une donnée inconnue. × signale plusieurs dessertes.',
          'C01, C02… identify cells within this file. Presence counts notifications containing the cell in any role. A dash means unavailable or uncertain. × means multiple serving cells.')):null
        ].filter(Boolean);
    }

    function carrierPanel(s) {
      const c=s.carrierCheck || {}, network=s.network || {};
      const from=(table, key, fallback=missing) => Object.prototype.hasOwnProperty.call(table,key) ? table[key] : fallback;
      const guidance=from({
        inconsistent:t('Relevés contradictoires pendant la transition réseau. Attendez la prochaine lecture.', 'Network readings disagree. Wait for the next update.'),
        emergency:t('Seul un service d’urgence est signalé. Vérifiez la SIM et la couverture.','Only emergency service is reported. Check SIM and coverage.'),
        sms_only:t('Le modem signale un service SMS seul. Vérifiez l’accès aux données avec votre opérateur.','The modem reports SMS-only service. Check data access with your carrier.'),
        absent:t('Éteignez le modem avant de vérifier la SIM.','Power down before checking the SIM.'),
        pending:t('SIM en cours de préparation. Attendez la prochaine lecture.','SIM initializing. Wait for the next reading.'),
        pin:t('La SIM demande son PIN. Vérifiez-le sur votre support SIM avant tout essai.','The SIM requests its PIN. Check your SIM documents before trying.'),
        puk:t('SIM bloquée. Demandez le PUK à votre opérateur.','SIM blocked. Ask your carrier for the PUK.'),
        personalization:t('Le modem demande un code de personnalisation. Contactez le fournisseur d’origine. Ne tentez pas le PIN de la SIM.','Modem personalization code requested. Contact the original provider. Do not try the SIM PIN.'),
        searching:t('Recherche d’un réseau. Vérifiez la couverture avant de modifier les bandes.','Searching for service. Check coverage before changing bands.'),
        denied:t('Enregistrement refusé. Vérifiez le forfait et le réseau autorisé auprès de votre opérateur. Ce refus ne prouve pas un verrouillage.','Registration denied. Check subscription and permitted networks with your carrier. A denial alone does not prove a lock.'),
        unregistered:t('Aucun enregistrement observé. Vérifiez la couverture et la sélection réseau.','No registration observed. Check coverage and network selection.'),
        roaming_policy:t('Itinérance détectée et désactivée dans les réglages. Vérifiez les frais et les conditions du forfait.','Roaming detected and disabled in settings. Check fees and plan terms.'),
        registered:t('Enregistrement confirmé. État de la liaison de données inconnu.','Registered. Data link status unknown.'),
        data_down:t('Enregistré sans liaison de données. Vérifiez l’APN Internet de votre forfait.','Registered without a data link. Check the Internet APN for your plan.'),
        attached:t('Enregistré avec liaison de données. Aucun test Internet effectué.','Registered with a data link. Internet reachability not tested.')
      },c.state,t('Diagnostic incomplet. Attendez une nouvelle lecture.','Incomplete diagnosis. Wait for another reading.'));
      const reg=key=>from({'home network':t('Réseau habituel','Home network'),roaming:t('Itinérance','Roaming'),
        searching:t('Recherche','Searching'),refused:t('Refusé','Denied'),'not registered':t('Non enregistré','Not registered')},key);
      const challenge=from({
        network:t('Code réseau requis','Network code required'),subset:t('Code de sous-réseau requis','Network subset code required'),
        provider:t('Code fournisseur requis','Provider code required'),corporate:t('Code entreprise requis','Corporate code required'),
        not_requested:t('Aucun code demandé avec cette SIM','No code requested with this SIM')
      }, c.lock, t('Indéterminé','Unknown'));
      const items=[
        [t('Réseau de service','Serving network'),clean(network.operator)],
        ['MCC / MNC',/^[0-9]{5,6}$/.test(network.mccmnc) ? network.mccmnc : missing],
        [t('Verrouillage opérateur','Carrier lock'),challenge],
        ['LTE / EPS',reg(network.registration)],['5G / 5GS',reg(network.registration5g)]
      ];
      if (c.mipc) {
        const state=from({HOME:'home network',ROAMING:'roaming',NOT_REGISTERED:'not registered',
          SEARCHING:'searching',DENIED:'refused',HOME_CSFB_NOT_PREF:'home network',ROAMING_CSFB_NOT_PREF:'roaming'},c.mipc);
        items.push([t('Service MIPC','MIPC service'),from({
          HOME_SMS_ONLY:t('SMS seuls','SMS only'),ROAMING_SMS_ONLY:t('SMS seuls en itinérance','Roaming, SMS only'),
          ATTACHED_ECC_ONLY:t('Urgences seules','Emergency only')},c.mipc,reg(state))]);
      }
      if (network.registration==='refused' && Number.isInteger(c.epsReject) && c.epsReject>0 && c.epsReject<=255)
        items.push([t('Cause de refus LTE','LTE reject cause'),String(c.epsReject)]);
      return block(t('Diagnostic opérateur','Carrier diagnostics'),note(guidance),rows(items),
        s.ca?.dcnr_restricted===true ? note(t('Le modem signale une restriction de la double connectivité 4G et 5G. Cela ne prouve pas un verrouillage SIM.',
          'The modem reports restricted 4G and 5G dual connectivity. This does not prove a SIM lock.')) : null,
        note(t('Le réseau affiché peut héberger votre opérateur. Une SIM acceptée ne garantit pas la compatibilité avec toutes les SIM.',
          'The displayed network may host your carrier. One accepted SIM does not prove compatibility with every SIM.')));
    }
    function mobile(s,g) {
      const l = s.lte || {}, n = s.nr || {}, caInfo = s.ca || {}, lock = s.cellLock || {};
      const ca = Array.isArray(l.bandwidths) && l.bandwidths.length === l.carriers &&
        l.carriers > 0 && l.carriers <= 16 && l.bandwidths.every(v=>valid(v,.1,100));
      const report=s.ecell, raw=report ? report.observations : s.cells;
      const cells=Array.isArray(raw) ? raw.slice(0,32).filter(Boolean) : [];
      const reason=report?.status==='umts'?t('Le relevé ECELL contient uniquement des entrées 3G UMTS.','ECELL reported only 3G UMTS entries.'):
        report?.status==='empty'?t('La liste ECELL est vide.','The ECELL list is empty.'):
        report?.status==='missing'?t('Aucun relevé ECELL reçu.','No ECELL report received.'):
        report?.status==='ambiguous'?t('Plusieurs réponses ECELL reçues. Comparaison impossible.','Multiple ECELL replies received. Comparison unavailable.'):
        report?.status==='unknown'?t('Format ECELL non reconnu.','Unrecognised ECELL format.'):null;
      const comboParts = [];
      if (latest.lte.band !== missing) {
        comboParts.push(latest.lte.band + (ca ? ' (' + l.bandwidths.join(' + ') + ' MHz)' : ''));
      }
      if (latest.nr.band !== missing) comboParts.push(latest.nr.band);
      const comboLabel = comboParts.length ? comboParts.join('  +  ') : missing;
      const yesNo = v => v === true ? t('Actif','Active') : v === false ? t('Inactif','Inactive') : missing;
      const lockText = lock.active === true
        ? (clean(lock.rat) + ' · PCI ' + fmt(lock.pci) + ' · ' + (lock.rat==='5G'?'NR-ARFCN ':'EARFCN ') + fmt(lock.arfcn) +
            (lock.persistent === true ? t(' · Persistant',' · Persistent') : t(' · Temporaire',' · Temporary')))
        : lock.active === false ? t('Aucun verrouillage','Unlocked') : missing;
      const e5gLabel = v => v===7 ? t('5G NSA + SA (7)','5G NSA + SA (7)') : v===5 ? t('5G NSA seul (5)','5G NSA only (5)') : v===3 ? t('5G SA seul (3)','5G SA only (3)') : v===1 ? t('5G désactivée (1)','5G disabled (1)') : missing;
      const wd = s.watchdog || {};
      const wdReasons = {
        none: t('Aucune coupure','No recovery'),
        tx_stall: t('Gel RX détecté','RX stall detected'),
        stale_wan: t('Contexte WAN figé','Stale WAN context'),
        no_network: t('Perte réseau','Network lost'),
        probe_failed: t('Sonde échouée','Probe failed'),
        modem_stopped: t('Modem arrêté','Modem stopped'),
        roaming_blocked: t('Itinérance bloquée','Roaming blocked')
      };
      const wdText = wd.state ? (
        (wd.state==='ok' ? t('Actif','Active') : wd.state==='recovering' ? t('Récupération','Recovering') : t('Dégradé','Degraded')) +
        ' · ' + (counter(wd.recoveries) ? wd.recoveries : 0) + ' ' + t('relance(s)','recovery(ies)') +
        (wd.last_reason && wd.last_reason !== 'none' ? ' · ' + (wdReasons[wd.last_reason] || clean(wd.last_reason)) : '') +
        (wd.probe_configured === true ? t(' · Sonde active',' · Active probe') : t(' · Gel RX passif',' · Passive RX-stall'))
      ) : missing;
      const apnInfo = s.apn || {};
      const curApn = clean(apnInfo.apn) !== missing ? clean(apnInfo.apn) : 'internet';
      if (!apnDraft) apnDraft = curApn;
      const roamVal = roamDraft != null ? roamDraft : (apnInfo.roaming === true);
      const apnReady = !!consoleReady('rat');
      const apnIn = node('input', {id:'uw-apn-input', placeholder:'internet', maxlength:63, autocomplete:'off'});
      apnIn.value = apnDraft;
      const apnLocked = () => !apnReady || sending || !/^[A-Za-z0-9][A-Za-z0-9._-]{0,62}$/.test(apnDraft.trim());
      apnIn.addEventListener('input', () => { apnDraft = apnIn.value; apnApply.disabled = apnLocked(); });
      const apnPresets = box('flex', ...[['internet','internet'],['gprs.swisscom.ch','Swisscom'],['free','Free'],['orange','Orange']].map(([val, lbl]) =>
        action((apnDraft.trim()===val?'✓ ':'')+lbl, () => { apnDraft = val; paint(); }, {id:'uw-apn-preset-'+val.replace(/[^a-z0-9]/gi,''), 'aria-pressed':String(apnDraft.trim()===val)})));
      const roamBtn = action(roamVal ? t('Itinérance autorisée (Oui)','Roaming allowed (Yes)') : t('Itinérance bloquée (Non)','Roaming blocked (No)'),
        () => { roamDraft = !roamVal; paint(); }, {id:'uw-roaming-toggle', 'aria-pressed':String(roamVal)});
      const apnApply = action(t('Appliquer APN & Itinérance','Apply APN & Roaming'),
        () => sendAction('apn:'+apnDraft.trim()+':'+(roamVal?1:0)), {id:'uw-apn-apply', class:'uw-submit'});
      apnApply.disabled = apnLocked();
      const apnCard = block(t('APN & Itinérance (1 clic)','APN & Roaming (1-click)'),
        line(box('muted', t('APN configuré · ','Configured APN · ') + clean(apnInfo.apn)), box('badge', roamVal ? t('Roaming ON','Roaming ON') : t('Roaming OFF','Roaming OFF'))),
        apnPresets,
        apnIn,
        line(roamBtn, apnApply),
        apnReady ? null : lockedCard());
      const rfGrid = grid(...['lte','nr'].map(key => {
          const r = latest[key];
          return block(radioName(key),rows([
            [t('Bande annoncée','Reported band'),r.band],['RSRP',power(r.rsrp)],['RSRQ',fmt(r.rsrq,'dB')],
            ['SINR',fmt(r.sinr,'dB')],['RSSI',power(r.rssi)],['PCI',fmt(r.pci)],['Cell ID',missing],
            ...(key==='lte' ? [['EARFCN',fmt(l.earfcn)],[t('Porteuses LTE','LTE carriers'),ca?l.carriers:missing],
              [t('Largeurs agrégées','Aggregate bandwidths'),ca?l.bandwidths.join(' + ')+' MHz':missing]] :
              [[t('NR-ARFCN observé','Observed NR-ARFCN'),fmt(n.arfcn)]])
          ]));
        }));
      rfGrid.setAttribute('class','uw-grid uw-expert-only');
      const mobileLinks = links([['network/network',t('APN · Interfaces → WAN → Modifier','APN · Interfaces → WAN → Edit')]]);
      mobileLinks.setAttribute('class','uw-block uw-expert-only');
      const tuneShortcut = action(t('Ouvrir les réglages radio','Open radio settings'),()=>{tab='tune';header();paint();});
      tuneShortcut.setAttribute('class','uw-expert-only');
      return [
        carrierPanel(s), apnCard,
        grid(block(g[0][0],rows([...g[0][1].slice(0,4),[t('Accès radio','Radio access'),technology(s)],
            [t('Verrouillage cellule','Cell lock'),lockText],[t('Watchdog WAN','WAN watchdog'),wdText]])),
          block('Modem',rows(g[1][1]),
            note(t('L’interrupteur physique sélectionne les antennes. Comparez les deux positions au même endroit.',
              'The physical switch selects the antennas. Compare both settings at the same location.')))),
        expertBlock(t('Agrégation & EN-DC','Carrier aggregation & EN-DC'),
          line(box('hero',comboLabel),
            box(caInfo.endc===true || caInfo.lte_active===true ? 'teal' : 'muted',
              caInfo.endc===true ? 'EN-DC · 5G NSA' : caInfo.lte_active===true ? t('CA LTE active','LTE CA active') : technology(s))),
          rows([
            [t('CA 4G LTE','LTE CA'), yesNo(caInfo.lte_active)],
            [t('Interrupteur CA modem (ECASW)','Modem CA switch (ECASW)'), yesNo(caInfo.ca_switch)],
            [t('Porteuses LTE (PCC + SCC)','LTE carriers (PCC + SCC)'), ca ? (l.carriers + ' · ' + l.bandwidths.join(' + ') + ' MHz (' + fmt(l.total_mhz,'MHz') + ')') : missing],
            [t('Option 5G modem (E5GOPT)','Modem 5G option (E5GOPT)'), e5gLabel(caInfo.e5g_opt)],
            [t('EN-DC (ancre 4G + 5G)','EN-DC (4G anchor + 5G)'), yesNo(caInfo.endc)],
            [t('5G NR disponible sur cellule','5G NR available on cell'), counter(caInfo.nr_available) ? (caInfo.nr_available > 0 ? t('Oui','Yes') + ' (' + caInfo.nr_available + ')' : t('Non','No')) : missing],
            [t('Restriction DCNR opérateur','Carrier DCNR restricted'), caInfo.dcnr_restricted===true ? t('Oui','Yes') : caInfo.dcnr_restricted===false ? t('Non','No') : missing],
            [t('VoPS (voix PS)','VoPS'), yesNo(caInfo.vops)],
            [t('Band steering auto','Auto band steering'), s.bandsteer?.enabled===true ? t('Activé','Enabled') : s.bandsteer?.enabled===false ? t('Désactivé','Disabled') : missing]
          ])),
        rfGrid,
        expertBlock(t('Cellules observées','Observed cells'),
          reason?note(reason):note(t('Classement par puissance RSRP. Cliquez sur une cellule pour préparer son verrouillage dans l’onglet Radio.',
            'Sorted by RSRP. Click a cell to prepare a cell lock in the Radio tab.')),
          reason?null:grid(...['4G','5G'].map(rat=>{
            const nr=rat==='5G', key=nr?'nr':'lte', fam=nr?5:4;
            const list=cells.filter(c=>c.rat===rat).map(c=>({...radioSample(c),channel:c.arfcn}))
              .sort((a,b)=>(b.rsrp??-999)-(a.rsrp??-999));
            return box('rf uw-'+key,title(radioName(key)),
              !list.length?note(t('Aucune entrée disponible','No entries available')):null,
              ...list.map(c=>{
                const okCh=counter(c.channel) && c.channel<=(nr?3279165:262143);
                const okPci=c.pci!=null && c.pci<=(nr?1007:503);
                const channel=okCh ? c.channel : missing;
                const pci=okPci ? c.pci : missing;
                const width=c.rsrp==null?0:Math.max(0,Math.min(100,(c.rsrp+140)*100/96));
                  const bandTag = c.band!==missing ? c.band : (okCh ? channelBand(fam, c.channel) : '');
                  return box('observation',
                  line(node('strong',{},'PCI '+pci), box('muted',(nr?'NR-ARFCN ':'EARFCN ')+channel)),
                  box('reception',c.rsrp==null?box('muted',t('RSRP inconnu','Unknown RSRP')):box('bar',node('div',{style:'width:'+width+'%'})),
                    node('strong',{},power(c.rsrp))),
                  line(box('muted','RSRQ '+fmt(c.rsrq,'dB')),bandTag?box('freq',bandTag):null,
                    okCh && okPci ? action(t('Verrouiller','Lock'),()=>{
                      manualCell=false; cellKey=[fam,c.channel,c.pci].join(':'); editor='cell'; tab='tune'; review=''; header(); paint();
                    }) : null));
              }));
          }))),
        mobileLinks,
        tuneShortcut
      ];
    }


    function tune(s) {
      const r = s.radioTrial || {}, lock = s.cellLock || {}, caInfo = s.ca || {};
      const isBands = editor === 'bands', isRat = editor === 'rat', isCell = editor === 'cell';
      const list = (v,max) => Array.isArray(v) && v.length <= max &&
        v.every((b,i) => Number.isInteger(b) && b>0 && b<=max && (!i || b>v[i-1])) ? v : [];
      const currentActive = {lte:list(r.lte,64), nr:list(r.nr,96)};
      const hwLte = list(r.hwLte,64), hwNr = list(r.hwNr,96);
      const allowed = {lte:hwLte.length ? hwLte : currentActive.lte, nr:hwNr.length ? hwNr : currentActive.nr};
      const baseline = currentActive.lte.join(',')+':'+currentActive.nr.join(',');
      const chosen = selected || currentActive;
      const stale = !!selected && savedMask !== baseline;
      const tag = (k,b) => (k==='lte'?'B':'n')+b;
      const ratModes = [
        [21, t('Auto · 5G SA + NSA + 4G','Auto · 5G SA + NSA + 4G')],
        [19, t('5G NSA + 4G LTE','5G NSA + 4G LTE')],
        [15, t('5G SA uniquement','5G SA only')],
        [3,  t('4G LTE uniquement','4G LTE only')]
      ];
      const currentRat = [3,15,19,21].includes(r.ratMode) ? r.ratMode : ([3,15,19,21].includes(s.network?.mode) ? s.network.mode : 21);
      const chosenRat = ratChoice != null ? ratChoice : currentRat;
      function change(fn) {
        fn(); review=''; demoResult=''; paint();
      }
      function choose(k, values) {
        change(() => { savedMask=baseline; selected={...chosen,[k]:values}; });
      }
      function preset(lteSet, nrSet) {
        const l = allowed.lte.filter(b => lteSet.includes(b));
        const n = allowed.nr.filter(b => nrSet.includes(b));
        if (!l.length || !n.length) return;
        change(() => { savedMask=baseline; selected={lte:l, nr:n}; });
      }
      function bandCard(k) {
        const bands=allowed[k], picks=chosen[k], observed=s[k]?.band;
        const active=bands.find(b=>tag(k,b)===observed);
        const shortcut=action(t('Bande observée','Observed only'),()=>choose(k,[active]),{id:'uw-observed-'+k});
        shortcut.disabled=!active || stale;
        const all=action(t('Toutes','All'),()=>choose(k,bands),{id:'uw-all-'+k});
        all.disabled=!bands.length || stale;
        return block(radioName(k),
          line(box('number uw-teal',picks.length+' / '+bands.length),
            box('muted',t('Observée · ','Observed · ')+(active?tag(k,active):missing))),
          bands.length ? box('bands',...bands.map(b=>{
            const on=picks.includes(b), name=tag(k,b);
            const btn=action(node('span',{},on?'✓ ':'',name),()=>choose(k,on ?
              picks.filter(x=>x!==b) : bands.filter(x=>x===b || picks.includes(x))),
              {id:'uw-band-'+name,'aria-pressed':String(on),'aria-label':name});
            btn.disabled=stale;
            return btn;
          })) : note(t('Masque indisponible. Aucune bande proposée.','Mask unavailable. No bands offered.')),
          box('flex',all,shortcut));
      }
      const lowLte = [5,8,12,13,14,17,18,19,20,26,28,29];
      const presetsBar = block(t('Profils rapides 4G / 5G','Quick 4G / 5G presets'),
        box('flex',
          action(t('Toutes matérielles','All hardware'),()=>preset(allowed.lte,allowed.nr),{id:'uw-preset-all'}),
          action(t('5G n78 + ancres 4G','5G n78 + 4G anchors'),()=>preset([1,3,7,20,28],[78]),{id:'uw-preset-n78'}),
          action(t('Haute capacité (sans < 1 GHz)','High capacity (no < 1 GHz)'),
            ()=>preset(allowed.lte.filter(b=>!lowLte.includes(b)),allowed.nr),{id:'uw-preset-high'})));
      const ratCard = block(t('Mode réseau (RAT)','Network mode (RAT)'),
        note(t('Choisissez la technologie préférée du modem. En mode « Appliquer et garder », le mode survit au redémarrage.',
          'Select preferred modem technology. In "Apply and keep" mode, the setting persists across reboots.')),
        box('choices uw-stacked',...ratModes.map(([code,label])=>action(
          (chosenRat===code?'✓ ':'')+label+(currentRat===code?t('  (actuel)','  (current)'):''),
          ()=>change(()=>{ratChoice=code;}),
          {id:'uw-rat-'+code,'aria-pressed':String(chosenRat===code)}))));
      const cells=new Map();
      function addCell(f,chan,pci,rsrp,first) {
        if (![4,5].includes(f) || !Number.isInteger(chan) || chan<0 || chan>(f===4?262143:3279165) ||
            !Number.isInteger(pci) || pci<0 || pci>(f===4?503:1007)) return;
        const key=[f,chan,pci].join(':');
        if (!cells.has(key)) cells.set(key,{f,chan,pci,rsrp,first,key});
      }
      addCell(4,s.lte?.earfcn,s.lte?.pci,s.lte?.rsrp,true);
      addCell(5,s.nr?.arfcn,s.nr?.pci,s.nr?.rsrp,true);
      for(const c of Array.isArray(s.cells)?s.cells.slice(0,32):[])
        addCell(c?.rat==='4G'?4:c?.rat==='5G'?5:0,c?.arfcn,c?.pci,c?.rsrp,false);
      const parsedManual = (() => {
        if (!manualCell) return null;
        if (!/^(0|[1-9][0-9]{0,6})$/.test(manualChan.trim()) || !/^(0|[1-9][0-9]{0,3})$/.test(manualPci.trim())) return null;
        const ch = Number(manualChan.trim()), pc = Number(manualPci.trim());
        if (ch > (manualRat===5 ? 3279165 : 262143) || pc > (manualRat===5 ? 1007 : 503)) return null;
        return {f:manualRat, chan:ch, pci:pc, key:[manualRat,ch,pc].join(':'), manual:true};
      })();
      const target = manualCell ? parsedManual : cells.get(cellKey);
      const cellName = c => {
        const b = channelBand(c.f, c.chan);
        return c.f+'G · PCI '+c.pci+' · '+(c.f===4?'EARFCN ':'NR-ARFCN ')+c.chan+(b?' · '+b:'')+(c.manual?t(' · Manuel',' · Manual'):'');
      };
      function cellCard(f) {
        const entries=[...cells.values()].filter(c=>c.f===f);
        return block(f===4?'4G LTE':'5G NR',
          entries.length ? box('choices uw-stacked',...entries.map(c=>{
            const ok=valid(c.rsrp,-160,-1), b=channelBand(f,c.chan);
            const bar=box('bar',node('div',{style:'width:'+ (ok?Math.round(100*Math.min(1,Math.max(0,(c.rsrp+130)/55))):0)+'%'}));
            return action(box('cellbody',
              line(node('strong',{},(!manualCell && cellKey===c.key?'✓ ':'')+'PCI '+c.pci),box('teal',power(ok?c.rsrp:null))),
              box('muted',(f===4?'EARFCN ':'NR-ARFCN ')+c.chan+(b?' · '+b:'')+' · '+
                (c.first?t('Première observée','First reported'):t('Voisine','Neighbour'))),bar),
              ()=>change(()=>{manualCell=false; cellKey=cellKey===c.key?'':c.key;}),
              {id:'uw-cell-'+c.key.replaceAll(':','-'),'aria-pressed':String(!manualCell && c.key===cellKey)});
          })) : note(t('Aucune cellule observée','No observed cells')));
      }
      const manualCard = (() => {
        if (!isCell) return null;
        const chIn = node('input',{id:'uw-man-chan',placeholder:manualRat===5?'NR-ARFCN (ex. 640320)':'EARFCN (ex. 1850)',maxlength:7,autocomplete:'off'});
        chIn.value = manualChan;
        chIn.addEventListener('input',()=>{ manualChan=chIn.value; manualCell=true; review=''; paint(); });
        const pciIn = node('input',{id:'uw-man-pci',placeholder:manualRat===5?'PCI (0–1007)':'PCI (0–503)',maxlength:4,autocomplete:'off'});
        pciIn.value = manualPci;
        pciIn.addEventListener('input',()=>{ manualPci=pciIn.value; manualCell=true; review=''; paint(); });
        const decoded = /^\d+$/.test(manualChan.trim()) ? channelBand(manualRat, Number(manualChan.trim())) : '';
        return block(t('Saisie manuelle (PCI + EARFCN / NR-ARFCN)','Manual entry (PCI + EARFCN / NR-ARFCN)'),
          box('flex',
            action('4G LTE',()=>change(()=>{manualRat=4; manualCell=true;}),{id:'uw-man-4g','aria-pressed':String(manualCell && manualRat===4)}),
            action('5G NR',()=>change(()=>{manualRat=5; manualCell=true;}),{id:'uw-man-5g','aria-pressed':String(manualCell && manualRat===5)})),
          box('flex', chIn, pciIn),
          note(decoded ? t('Bande détectée : ','Detected band: ') + decoded
            : t('Utile si une cellule voisine (ex. B7/B1) n’apparaît pas à l’instant T dans +ECELL. Rollback automatique si l’accroche échoue.',
                'Useful when a neighbour cell (e.g. B7/B1) is momentarily absent from +ECELL. Automatic rollback if lock fails.')));
      })();
      const lockStatusCard = isCell && (lock.active === true || lock.persistent === true) ? block(
        t('Verrouillage actuellement actif','Currently active cell lock'),
        line(box('summary', (lock.active===true ? (clean(lock.rat)+' · PCI '+fmt(lock.pci)+' · '+fmt(lock.arfcn)) : t('Enregistré en UCI','Saved in UCI'))),
          box('teal', lock.persistent===true ? t('Persistant (UCI)','Persistent (UCI)') : t('Temporaire','Temporary')))) : null;
      const summary = isBands ? ['lte','nr'].map(k=>chosen[k].map(b=>tag(k,b)).join(', ') || missing).join('  /  ')
        : isRat ? (ratModes.find(([c])=>c===chosenRat)?.[1] || String(chosenRat))
        : target?cellName(target):t('Choisir une cellule ci-dessus ou saisir PCI + ARFCN','Select a cell above or enter PCI + ARFCN');
      const proposed = chosen.lte.join(',')+':'+chosen.nr.join(',');
      const prefixAct = persistApply ? 'apply-' : '';
      const cellProp = manualCell && parsedManual ? (prefixAct+'cell-manual:'+parsedManual.key) : (prefixAct+'cell:'+cellKey);
      const proposal = isBands ? prefixAct+'bands:'+proposed : isRat ? prefixAct+'rat:'+chosenRat : cellProp;
      const ready = (r.kind===editor || r.kind==='radio') && typeof r.window==='string' && /^[a-f0-9]{32}$/.test(r.window);
      const labels={
        running:t('Opération en cours. Contrôles du lien avant validation ou restauration.','Operation running. Checking link before commit or restore.'),
        restored:t('Essai terminé. Réglage initial relu.','Trial completed. Initial setting read back.'),
        applied:t('Réglage appliqué et persisté en UCI après validation du lien.','Setting applied and saved to UCI after link verification.'),
        restore_failed:t('Retour non confirmé. Contrôler sur la console locale.','Restore unverified. Check the local console.'),
        failed:t('Opération refusée ou interrompue. Consulter la console.','Operation refused or interrupted. Check the console.'),
        locked:t('Verrou radio présent. Vérifier la console.','Radio busy or locked. Check the console.'),
        link_unverified:t('Réglage rétabli, liaison à vérifier.','Setting restored, check the link.'),
        queued:t('Demande transmise. Attente du contrôle local.','Request submitted. Waiting for the local check.'),
        error:t('Envoi non confirmé. Vérifier la console avant de réessayer.','Submission unconfirmed. Check the console before retrying.')
      };
      const nsaActive = s.network?.act === 13 || (s.network?.act === 7 && caInfo.endc === true);
      const cellActOk = !target ? false : target.f === 4 ? (s.network?.act === 7 || nsaActive) : (s.network?.act === 11);
      const invalid = isBands ? stale ? t('Le masque a changé. Réinitialiser la sélection.','Mask changed. Reset the selection.')
        : !chosen.lte.length || !chosen.nr.length ? t('Conserver au moins une bande par technologie.','Keep at least one band per technology.')
        : proposed===baseline ? t('Modifier une bande pour préparer un changement.','Change a band to prepare a change.') : ''
        : isRat ? (chosenRat===currentRat ? t('Sélectionner un mode différent du mode actuel.','Select a mode different from the current one.') : '')
        : !target ? (cellKey?t('Cellule disparue. Refaire la sélection.','Cell disappeared. Select again.'):summary)
        : !simulation && !cellActOk ?
          t('Verrouillage 4G disponible en 4G LTE et 5G NSA (ancre) ; verrouillage 5G uniquement en 5G SA.','4G lock available on LTE and 5G NSA (anchor); 5G lock requires 5G SA.') : '';
      const allowedNow=simulation || (ready && !r.state && s.modem.sim==='READY' && s.wan.up===true &&
        s.bandsteer?.enabled!==true && performance.now()-lastRead<30000 && live && outcome!=='queued');
      const signature=JSON.stringify([proposal,r.window,baseline,s.network.act,s.network.mccmnc,s.modem.firmware]);
      if (review!==signature || invalid || !allowedNow) review='';
      async function sendProposal(prop) {
        if (sending || !allowedNow || busy || !page.isConnected) return;
        if (simulation) { demoResult=prop; paint(); return; }
        sending=true; paint();
        try {
          const trial=rpc.declare({object:'ultra-radio',method:'trial',params:['proposal','window']});
          const response=await trial(prop,r.window);
          outcome=response?.queued===true?'queued':'error';
        } catch(e) {outcome='error';}
        finally {sending=false; paint();}
      }
      const submit=action(review ? (simulation?t('Confirmer la simulation','Confirm simulation'):
          persistApply ? t('Confirmer et garder (UCI)','Confirm and keep (UCI)') : t('Confirmer l’essai','Confirm trial'))
        : t('Vérifier la sélection','Review selection'), async()=>{
        if (sending || invalid || !allowedNow || busy || !page.isConnected) return;
        if (!review) {review=signature; paint(); return;}
        if (review!==signature || (!simulation && performance.now()-lastRead>=30000)) {review='';paint();return;}
        review='';
        if (simulation) { demoResult=summary; paint();return; }
        await sendProposal(proposal);
      },{id:'uw-radio-submit',class:'uw-submit'});
      submit.disabled=!!invalid || !allowedNow || sending;
      const reset=action(t('Réinitialiser','Reset'),()=>change(()=>{selected=null; cellKey=''; manualCell=false; manualChan=''; manualPci=''; ratChoice=null; demoResult='';}),{id:'uw-reset'});
      const unlockBtn = isCell && (lock.active===true || lock.persistent===true) ? action(
        t('Déverrouiller la cellule','Unlock cell'), ()=>sendProposal('unlock:0'), {id:'uw-unlock-cell'}) : null;
      if (unlockBtn) unlockBtn.disabled = !allowedNow || sending;
      const resetBandsBtn = isBands && r.persistentMask===true ? action(
        t('Restaurer toutes les bandes (UCI)','Restore all bands (UCI)'), ()=>sendProposal('reset-bands:0'), {id:'uw-reset-bands'}) : null;
      if (resetBandsBtn) resetBandsBtn.disabled = !allowedNow || sending;
      const e5gOpts = [
        [7, t('5G NSA + SA (7)','5G NSA + SA (7)')],
        [5, t('5G NSA seul (5)','5G NSA only (5)')],
        [3, t('5G SA seul (3)','5G SA only (3)')],
        [1, t('5G désactivée (1)','5G disabled (1)')]
      ];
      const e5gCard = isRat ? block(t('Architecture 5G modem (AT+E5GOPT)','Modem 5G architecture (AT+E5GOPT)'),
        note(t('Débloque la 5G SA + NSA (7) sur les modems bridés d’origine en NSA seul (5). Persisté en UCI.',
          'Unlocks 5G SA + NSA (7) on modems factory-locked to NSA only (5). Persisted to UCI.')),
        box('flex',...e5gOpts.map(([val,lbl])=>{
          const b = action((caInfo.e5g_opt===val?'✓ ':'')+lbl, ()=>sendProposal('e5g:'+val),
            {id:'uw-e5g-'+val,'aria-pressed':String(caInfo.e5g_opt===val)});
          b.disabled = !allowedNow || sending;
          return b;
        })),
        line(box('muted',t('Actions lien mobile','Mobile link actions')),
          box('flex',
            Object.assign(action(t('Reconnexion WAN','Reconnect WAN'),()=>sendProposal('reconnect:0'),{id:'uw-reconnect'}),{disabled:!allowedNow||sending}),
            Object.assign(action(t('Reset RF doux (mode avion)','Soft RF reset (airplane)'),()=>sendProposal('radio-reset:0'),{id:'uw-rf-reset'}),{disabled:!allowedNow||sending})))) : null;
      const caCard = isBands ? block(t('Interrupteur d’agrégation CA (AT+ECASW)','Carrier Aggregation switch (AT+ECASW)'),
        note(t('Active ou désactive l’agrégation de porteuses au niveau baseband et la persiste en UCI.',
          'Toggles baseband Carrier Aggregation and persists it to UCI.')),
        box('flex',...[[1,t('CA activée (1)','CA enabled (1)')],[0,t('CA désactivée (0)','CA disabled (0)')]].map(([val,lbl])=>{
          const isCur = (val===1 && caInfo.ca_switch===true) || (val===0 && caInfo.ca_switch===false);
          const b = action((isCur?'✓ ':'')+lbl, ()=>sendProposal('ca:'+val),
            {id:'uw-ca-'+val,'aria-pressed':String(isCur)});
          b.disabled = !allowedNow || sending;
          return b;
        }))) : null;
      const modeSwitch = box('flex',
        action(t('Essai 60 s (retour auto)','60 s trial (auto-revert)'),()=>change(()=>{persistApply=false;}),
          {id:'uw-apply-trial','aria-pressed':String(!persistApply)}),
        action(t('Appliquer et garder (UCI)','Apply and keep (UCI)'),()=>change(()=>{persistApply=true;}),
          {id:'uw-apply-keep','aria-pressed':String(persistApply)}));
      const state=Object.prototype.hasOwnProperty.call(labels,r.state)?r.state:outcome;
      return [
        box('flex uw-split',box('flex',
            action(t('Bandes 4G / 5G','4G / 5G bands'),()=>change(()=>{editor='bands';demoResult='';}),{id:'uw-mode-bands','aria-pressed':String(isBands)}),
            action(t('Mode réseau (RAT)','Network mode (RAT)'),()=>change(()=>{editor='rat';demoResult='';}),{id:'uw-mode-rat','aria-pressed':String(isRat)}),
            action(t('Verrouillage de cellule','Cell lock'),()=>change(()=>{editor='cell';demoResult='';}),{id:'uw-mode-cell','aria-pressed':String(isCell)})),
          box('badge',simulation?t('Simulation locale','Local simulation'):ready?t('Console prête','Console ready'):t('Préparation locale','Local draft'))),
        note(isBands?t('Sélectionnez les bandes LTE et 5G NR à activer. En mode « Appliquer et garder », toutes les bandes matérielles restent accessibles.',
          'Select LTE and 5G NR bands to enable. In "Apply and keep" mode, all hardware bands remain selectable.'):
          isRat?t('Choisissez le mode RAT (Auto 5G+4G, 5G NSA, 5G SA ou 4G seule). Rollback automatique si la liaison tombe.',
          'Choose the RAT mode (Auto 5G+4G, 5G NSA, 5G SA or LTE only). Automatic rollback if the link drops.'):
          t('Choisissez une fréquence et un PCI observés ensemble. En 5G NSA, verrouillez l’ancre 4G LTE.',
          'Choose a frequency and PCI observed together. On 5G NSA, lock the 4G LTE anchor cell.')),
        isBands ? presetsBar : null,
        lockStatusCard,
        isBands ? grid(bandCard('lte'),bandCard('nr')) : isRat ? ratCard : grid(cellCard(4),cellCard(5)),
        e5gCard,
        caCard,
        manualCard,
        block(t('Votre sélection','Your selection'),modeSwitch,box('summary',summary),
          invalid?box('warn',invalid):null,
          !simulation && !allowedNow ? (ready ? note(t('Application désactivée. Suivi actif, SIM prête et liaison mobile requis.','Applying is disabled. Live tracking, ready SIM and mobile link required.')) : lockedCard()):null,
          review ? box('warn',simulation?t('Simulation uniquement. Aucune commande envoyée.','Simulation only. No commands sent.'):
            persistApply ? t('Risque de coupure mobile. 12 contrôles de 5 s : si la liaison tient, le réglage est sauvegardé en UCI ; sinon restauration automatique.',
              'The mobile link may drop. Twelve 5 s checks: if healthy, saved to UCI; otherwise automatic rollback.') :
            t('Risque de coupure mobile. Essai de 12 contrôles espacés de 5 secondes, puis tentative de restauration. Aucun redémarrage automatique.',
              'The mobile link may drop. Twelve checks five seconds apart, then a restore attempt. No automatic reboot.')):null,
          line(box('flex',submit,review?action(t('Annuler','Cancel'),()=>{review='';paint();}):null,unlockBtn,resetBandsBtn),reset),
          node('p',{role:'status'},demoResult?t('Simulation terminée · ','Simulation complete · ')+demoResult:labels[state]||''))].filter(Boolean);
    }


    function signalScore(l, n) {
      const clamp = (v, lo, hi) => Math.max(0, Math.min(100, (v - lo) * 100 / (hi - lo)));
      const one = r => {
        if (!r) return null;
        const pts = [];
        if (Number.isFinite(r.rsrp)) pts.push(clamp(r.rsrp, -125, -75));
        if (Number.isFinite(r.sinr)) pts.push(clamp(r.sinr, -5, 25));
        return pts.length ? pts.reduce((a,b)=>a+b,0)/pts.length : null;
      };
      const s4 = one(l), s5 = one(n);
      if (s4 != null && s5 != null) return Math.round(s4 * 0.45 + s5 * 0.55);
      return s5 != null ? Math.round(s5) : s4 != null ? Math.round(s4) : null;
    }

    function position() {
      const avg = placement(history,radio,start), r = latest[radio];
      const curScore = signalScore(latest.lte, latest.nr);
      if (curScore != null && (peakScore == null || curScore > peakScore)) peakScore = curScore;
      if (Number.isFinite(r.rsrp) && (peakRsrp == null || r.rsrp > peakRsrp)) peakRsrp = r.rsrp;
      if (Number.isFinite(r.sinr) && (peakSinr == null || r.sinr > peakSinr)) peakSinr = r.sinr;
      const curPci = r.pci != null ? r.pci : latest.lte.pci;
      if (basePci == null && curPci != null) basePci = curPci;
      const pciChanged = basePci != null && curPci != null && curPci !== basePci;
      const label = t('Nom de l’emplacement','Location name');
      const name = node('input',{id:'uw-name','aria-label':label,placeholder:label,maxlength:32,autocomplete:'off'});
      name.value = draft;
      name.addEventListener('input',()=>{ draft = name.value; });
      const feedbackText = {
        stale:t('Relancez la mesure avant d’enregistrer.','Restart sampling before saving.'),
        saved:t('Comparaison enregistrée sur ce navigateur.','Comparison saved in this browser.'),
        denied:t('Stockage indisponible. Aucune modification enregistrée.','Storage unavailable. No changes saved.'),
        removed:t('Résultats locaux effacés.','Local results cleared.'),
        full:t('Douze emplacements enregistrés. Effacez les résultats pour recommencer.',
          'Twelve locations saved. Clear the results to start over.'),
        empty:t('Saisissez un nom.','Enter a name.')
      };
      const reset = () => { start = performance.now(); peakScore=null; peakRsrp=null; peakSinr=null; basePci=null; feedback = ''; paint(); };
      const save = action(t('Enregistrer ici','Save here'),()=>{
        if (performance.now() - latest.clock > 30000 || Date.now() - latest.now > 30000) feedback = 'stale';
        else if (!draft.trim()) feedback = 'empty';
        else if (places.length >= 12) feedback = 'full';
        else {
          const place = {...avg,name:clean(draft.trim().slice(0,32))};
          try {
            localStorage.setItem(placesKey,JSON.stringify([...places,place]));
            places.push(place);
            draft = '';
            start = performance.now();
            feedback = 'saved';
          } catch (e) { feedback = 'denied'; }
        }
        paint();
      },{id:'uw-save'});
      save.disabled = avg.count < 3 || performance.now()-latest.clock > 30000;
      const clear = action(t('Effacer les comparaisons','Clear comparisons'),()=>{
        if (!window.confirm(t('Effacer tous les résultats de ce navigateur ?','Clear all results in this browser?'))) return;
        try {
          localStorage.removeItem(placesKey);
          places.length = 0;
          feedback = 'removed';
        } catch (e) { feedback = 'denied'; }
        paint();
      },{id:'uw-clear'});
      function summary(p) {
        return rows([['SINR',fmt(p.sinr,'dB')],['RSRP',power(p.rsrp)],['RSRQ',fmt(p.rsrq,'dB')],
          [t('Écart type du SINR','SINR standard deviation'),fmt(p.spread,'dB')]]);
      }
      return [
        block(t('Trouver le meilleur emplacement','Find the best location'),
          note(t('Choisissez une radio. Déplacez le modem, puis relancez la mesure. Gardez la même orientation et attendez au moins trois lectures complètes.',
            'Choose a radio. Move the modem, then restart sampling. Keep the same orientation and wait for at least three complete readings.')),
          box('flex',...['lte','nr'].map(k => action(radioName(k),()=>{radio=k;reset();},
            {id:'uw-'+k,'aria-pressed':String(k===radio)})),
            action(t('Relancer la mesure','Restart sampling'),reset,{id:'uw-reset'}))),
        block(t('Radar d’alignement 4G + 5G','4G + 5G alignment radar'),
          box('metrics',
            metric(t('Score combiné','Combined score'), curScore!=null ? (curScore+' / 100') : missing, curScore, 'uw-teal'),
            metric(t('Pic atteint (session)','Session peak'), peakScore!=null ? (peakScore+' / 100'+(curScore!=null && curScore<peakScore ? ' ('+(curScore-peakScore)+')' : '')) : missing, peakScore, 'uw-blue'),
            metric(t('Meilleur RSRP','Peak RSRP'), power(peakRsrp), null, 'uw-teal'),
            metric(t('Meilleur SINR','Peak SINR'), fmt(peakSinr,'dB'), null, 'uw-blue')),
          pciChanged ? box('warn', t('Changement d’antenne/secteur détecté : PCI ','Cell sector change detected: PCI ') + basePci + ' → ' + curPci) : null),
        grid(block('SINR · '+radioName(radio),box('hero',fmt(r.sinr,'dB')+' · '+quality(r.sinr)),
          chart('SINR · '+radioName(radio),'dB',[p=>p[radio].sinr],start),
          note(t('Qualité indicative selon le SINR. Aucun test de débit automatique.',
            'Approximate quality based on SINR. No automatic speed tests.'))),
          block(t('Moyennes glissantes','Rolling averages')+' · '+avg.count+'/'+windowSize,
            summary(avg), name, save,
            note(t('Le nom et les résultats resteront dans ce navigateur. Évitez les noms privés.',
              'The name and results will stay in this browser. Avoid private names.')))),
        feedback ? node('div',{role:'status'},feedbackText[feedback]) : null,
        ...(places.length ? [line(title(t('Comparaisons locales','Local comparisons')),clear),
          note(t('Comparez une même radio. Privilégiez un SINR élevé et un écart type faible. Un RSRP et un RSRQ moins négatifs sont préférables.',
            'Compare the same radio. Prefer high SINR with low variation and less negative RSRP and RSRQ.')),
          grid(...places.map(p=>block(clean(p.name)+' · '+radioName(p.radio)+' · '+p.count+'/'+windowSize,summary(p))))] : [])
      ];
    }

    function stats() {
      function totals(caption,total) {
        return block(caption,rows([[t('Réception','Received'),mb(total.rx)],[t('Envoi','Sent'),mb(total.tx)]]));
      }
      const download = action(t('Exporter en CSV','Export CSV'),()=>{
        const url = URL.createObjectURL(new Blob([csv(history)],{type:'text/csv;charset=utf-8'}));
        node('a',{download:'ultrawrt.csv',href:url}).click();
        window.setTimeout(()=>URL.revokeObjectURL(url),1000);
      },{id:'uw-csv'});
      return [
        line(title(t('Session en cours','Current session')),download),
        note(t('Uniquement les intervalles observés sur cette page, selon l’heure locale. Les totaux sont partiels. Les pauses et remises à zéro ne sont pas comptées.',
          'Only intervals observed on this page, using local time. Totals are partial. Pauses and resets are excluded.')),
        grid(totals(t('Aujourd’hui','Today'),today),totals(t('Ce mois','This month'),month)),
        grid(traffic(),block('SINR · 4G / 5G',box('metrics',metric('4G LTE',fmt(latest.lte.sinr,'dB'),null,'uw-teal'),
          metric('5G NR',fmt(latest.nr.sinr,'dB'),null,'uw-blue')),
          chart('SINR LTE / NR','dB',[p=>p.lte.sinr,p=>p.nr.sinr]))),
        block('RSRP · 4G / 5G',box('metrics',metric('4G LTE',power(latest.lte.rsrp),null,'uw-teal'),
          metric('5G NR',power(latest.nr.rsrp),null,'uw-blue')),
          chart('RSRP LTE / NR','dBm',[p=>p.lte.rsrp,p=>p.nr.rsrp])),
        block(t('Coupures WAN observées','Observed WAN drops'),
          note(t('Derniers passages de l’état actif à inactif. Une lecture manquante ne compte pas comme une coupure.',
            'Latest up-to-down transitions. A missing reading is not counted as a drop.')),
          note(drops.length ? drops.map(time).join(' · ') : missing)),
        links([['network/diagnostics',t('Diagnostic réseau','Network diagnostics')],
          ['status/realtime/bandwidth',t('Trafic des interfaces','Interface traffic')]])
      ];
    }
    // Shield is independent of the cellular snapshot. Never poll DNS data on other tabs.
    async function readShield() {
      if (shield.loading || shield.sending) { paint(); return; }
      shield.loading=true;
      shield.lastRead=performance.now();
      if (!shield.data) paint();
      try {
        const data=await rpc.declare({object:'ultra-shield',method:'status'})();
        if (!data || !['standard','strict','family','adguard'].includes(data.profile) ||
            !['enabled','active','auto','history','busy'].every(k=>typeof data[k]==='boolean') ||
            !['allow','deny'].every(k=>typeof data[k]==='string') || !counter(data.paused)) throw Error();
        if (tab==='shield') {
          shield.data=data;
          if (!shield.draft?.dirty) shield.draft={
            profile:data.profile,auto:data.auto,history:data.history,
            allow:data.allow.split(',').join('\n'),deny:data.deny.split(',').join('\n')
          };
        }
      } catch (e) { shield.data=null; }
      finally {
        shield.loading=false;
        if (tab==='shield' && page.isConnected) paint();
      }
    }
    async function sendShield(verb,question,args=['standard','','','0','0']) {
      if (tab!=='shield' || !page.isConnected || !shield.data || shield.data.busy ||
          shield.loading || shield.sending || !window.confirm(question)) return;
      shield.sending=true;
      shield.message='';
      paint();
      try {
        const submit=rpc.declare({object:'ultra-shield',method:'submit',
          params:['action','profile','allow','deny','auto','history']});
        const res=await submit(verb,...args);
        if (res?.queued!==true) shield.message='rejected';
        else if (verb==='enable' && shield.draft) shield.draft.dirty=false;
      } catch (e) { shield.message='unknown'; }
      finally { shield.sending=false; }
      // Only a fresh status can attest to the result. Never treat "queued" as "enabled".
      if (tab==='shield' && page.isConnected) await readShield();
    }
    function shieldHistory(stats) {
      if (!stats || !counter(stats.total)) return note(t('Statistiques indisponibles.','Statistics unavailable.'));
      const hourly=shield.period==='hourly', values=stats[shield.period];
      const period=(id,label)=>action(label,()=>{ shield.period=id; paint(); },
        {id:'uw-shield-'+id,'aria-pressed':String(shield.period===id)});
      const chart=box('plot');
      if (Array.isArray(values) && values.length===(hourly?24:30) && values.every(counter)) {
        const peak=Math.max(...values);
        const labels=values.map((v,i)=>(i-values.length+1)+' '+(hourly?'h':t('j','d'))+' · '+fmt(v));
        chart.append(line(box('muted',t('Maximum','Peak')+' · '+fmt(peak)),box('muted','UTC')),
          node('div',{'class':'uw-shield-chart',role:'img','aria-label':labels.join(', ')},
            ...values.map((n,i)=>node('span',{title:labels[i],style:'height:'+(peak?n*100/peak:0)+'%'}))),
          line(box('muted',hourly?t('−23 h','−23 h'):t('−29 j','−29 d')),box('muted',t('Maintenant','Now'))));
      } else chart.appendChild(note(t('Historique indisponible.','History unavailable.')));
      const top=Array.isArray(stats.top) ? stats.top.slice(0,10).filter(row=>Array.isArray(row) &&
        typeof row[0]==='string' && /^[a-z0-9.-]{1,253}$/i.test(row[0]) && counter(row[1])) : [];
      return box('grid',
        block(t('Requêtes DNS bloquées','Blocked DNS queries'),
          line(box('hero',fmt(stats.total)),box('flex uw-tools',period('hourly','24 h'),period('daily',t('30 jours','30 days')))),
          chart,note(t('Total depuis le dernier effacement ou redémarrage.','Total since last reset or reboot.'))),
        block(t('Domaines les plus bloqués','Most blocked domains'),
          top.length ? rows(top.map(([domain,n])=>[domain,fmt(n)])) : note(t('Aucun domaine à afficher.','No domains to show.'))));
    }
    function shieldView() {
      const s=shield.data, d=shield.draft;
      const pending=shield.sending || s?.busy;
      refresh.disabled=shield.loading || shield.sending;
      status.textContent=pending ? t('Shield · traitement en cours…','Shield · processing…') :
        shield.loading ? t('Lecture de Shield…','Reading Shield…') :
        s ? t('Shield · état du filtrage DNS','Shield · DNS filtering status') : t('Shield indisponible','Shield unavailable');
      if (!s || !d) return [block('UltraWRT Shield',note(shield.loading ?
        t('Lecture du service DNS…','Reading DNS service…') :
        t('Vérifiez le service Shield et les droits LuCI, puis actualisez.','Check the Shield service and LuCI permissions, then refresh.')))];
      const pro=uiMode==='expert', advanced=s.profile==='adguard', paused=s.paused>0;
      const labels={standard:'Standard',strict:'Strict',family:t('Famille','Family'),adguard:'AdGuard Home'};
      const msg={
        download:t('Échec de la mise à jour des listes. Vérifiez la connexion et la date du modem.','List update failed. Check connectivity and router time.'),
        conflict:t('Configuration DNS incompatible. Vérifiez les services concurrents.','DNS configuration conflict. Check other DNS services.'),
        invalid:t('Réglages refusés. Vérifiez les domaines.','Settings rejected. Check the domains.'),
        dns:t('Le contrôle DNS a échoué. Vérifiez dnsmasq.','DNS check failed. Check dnsmasq.'),
        adguard:t('AdGuard Home indisponible. Vérifiez son service local.','AdGuard Home unavailable. Check its local service.'),
        recovered:t('Retour au DNS classique. Vérifiez le service avant de réactiver le filtrage.','Standard DNS restored. Check the service before enabling filtering again.'),
        system:t('Erreur du service Shield. Vérifiez la configuration locale.','Shield service error. Check local configuration.'),
        rejected:t('Demande refusée. Vérifiez les droits et les réglages.','Request rejected. Check permissions and settings.'),
        unknown:t('Réponse perdue. Vérifiez l’état avant de réessayer.','Response lost. Check status before retrying.')
      };
      const mark=svg('svg',{width:36,height:40,viewBox:'0 0 36 40','aria-hidden':true,'class':s.active?'uw-on':''});
      mark.appendChild(svg('path',{d:'M18 2L33 8V18Q33 31 18 38Q3 31 3 18V8Z'+(s.active?'M11 19L16 24L25 14':''),
        stroke:'currentColor','stroke-width':2.5,'stroke-linecap':'round','stroke-linejoin':'round',fill:'none'}));
      const state=paused?t('En pause · ','Paused · ')+Math.ceil(s.paused/60)+' min':
        s.active?t('Filtrage actif','Filtering active'):s.enabled?t('Filtrage inactif','Filtering inactive'):t('Désactivé','Off');
      const control=(verb,label,question)=>{
        const b=action(label,()=>sendShield(verb,question),{id:'uw-shield-'+verb});
        b.disabled=!!pending;
        return b;
      };
      const resetNotice=s.history?t(' L’historique local sera effacé.',' Local history will be cleared.'):'';
      const controls=box('flex',
        paused ? control('resume',t('Reprendre','Resume'),t('Reprendre le filtrage DNS ?','Resume DNS filtering?')) :
        s.active ? control('pause',t('Pause 15 min','Pause 15 min'),t('Suspendre le filtrage sur le réseau pendant 15 minutes ?','Pause network filtering for 15 minutes?')+resetNotice) : null,
        s.enabled && !advanced && !paused ? control('refresh',t('Mettre à jour les listes','Update lists'),
          t('Télécharger les listes HaGeZi depuis GitHub et actualiser le DNS ?','Download HaGeZi lists from GitHub and refresh DNS?')) : null,
        s.enabled ? control('disable',t('Désactiver','Disable'),t('Revenir au DNS classique en conservant vos réglages ?','Return to standard DNS and keep your settings?')+resetNotice) : null);
      const easyGuard=!pro && (advanced || d.profile==='adguard');
      const overview=block('UltraWRT Shield',
        line(box('shield-mark',mark,box('hero',state)),box('badge',labels[s.profile])),
        s.error ? box('warn',Object.hasOwn(msg,s.error)?msg[s.error]:msg.system) : null,
        shield.message ? box('warn',msg[shield.message]) : null,
        s.enabled && !advanced ? box('metrics',
          metric(t('Règles chargées','Loaded rules'),counter(s.rules)?fmt(s.rules):missing),
          metric(t('Dernière mise à jour','Last update'),valid(s.updated,1,8640000000000)?
            new Date(s.updated*1000).toLocaleString(lang.locale,{dateStyle:'short',timeStyle:'short'}):missing)) : null,
        note(t('Seuls les appareils qui utilisent le DNS du modem sont concernés. Un DNS privé peut contourner le filtre.',
          'Filtering applies to devices using the router DNS. Private DNS can bypass it.')),
        easyGuard ? note(t('Passez en mode Pro pour gérer AdGuard Home.','Switch to Pro to manage AdGuard Home.')) : controls);
      if (easyGuard) return [overview];
      const choose=(id,description)=>{
        const b=action(node('span',{},node('strong',{},labels[id]),description),()=>{
          d.profile=id; d.dirty=true; paint();
        },{id:'uw-shield-'+id,'aria-pressed':String(d.profile===id)});
        b.disabled=!!pending;
        return b;
      };
      const profiles=box('shield-profiles',
        choose('standard',t('Publicités et traceurs courants','Common ads and trackers')),
        choose('strict',t('Filtrage renforcé, risque de faux positifs','Broader filtering, more false positives')),
        choose('family',t('Standard et sites pour adultes','Standard plus adult sites')),
        pro ? choose('adguard',t('Service avancé distinct','Separate advanced service')) : null);
      const settings=block(t('Profil de protection','Protection profile'),profiles);
      const useAG=d.profile==='adguard';
      const save=action(s.enabled?t('Appliquer','Apply'):t('Activer Shield','Enable Shield'),()=>{
        if (save.disabled) return;
        const q=useAG ? t('Utiliser AdGuard Home pour le DNS du réseau ? Les règles et exceptions de Shield seront remplacées.',
          'Use AdGuard Home for network DNS? This replaces Shield rules and exceptions.')+resetNotice :
          t('Appliquer le profil ','Apply the ')+labels[d.profile]+t(' au réseau et autoriser le téléchargement des listes HaGeZi depuis GitHub ?',' profile to the network and allow downloading HaGeZi lists from GitHub?')+
          (d.history?t(' Le modem consignera temporairement les requêtes DNS et leurs adresses clientes en mémoire.',
            ' The router will temporarily log DNS queries and client addresses in memory.'):resetNotice);
        return sendShield('enable',q,useAG ? ['adguard','','','0','0'] :
          [d.profile,domains('allow').join(','),domains('deny').join(','),d.auto?'1':'0',d.history?'1':'0']);
      },{id:'uw-shield-enable','class':'uw-submit'});
      const domains=key=>[...new Set(d[key].toLowerCase().split(/[,\s]+/).filter(Boolean))];
      if (useAG) {
        const ag={
          ready:t('Prêt','Ready'),absent:t('Paquet absent','Package absent'),stopped:t('Service arrêté','Service stopped'),
          unconfigured:t('Configuration requise','Setup required'),unsafe:t('Configuration non sûre','Unsafe configuration')
        };
        save.disabled=!!pending || s.adguard!=='ready';
        settings.append(line(title('AdGuard Home'),box('badge',Object.hasOwn(ag,s.adguard)?ag[s.adguard]:missing)),
          note(t('Consultez docs/AdGuard.md avant d’installer le paquet. Préparez la configuration en SSH avec ultra-adguard setup. Accédez à 127.0.0.1:3000 via un tunnel SSH.',
            'See docs/AdGuard.md before installing the package. Prepare it over SSH using ultra-adguard setup. Access 127.0.0.1:3000 through an SSH tunnel.')),
          note(t('AdGuard gère ses propres filtres et journaux.','AdGuard manages its own filters and logs.')));
      } else {
        const hint=node('div',{id:'uw-shield-validation','class':'uw-warn',role:'status'});
        const domainOK=name=>name.length<=127 && /^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$/.test(name) &&
          !/(^|\.)(lan|local|localhost|invalid|test|arpa)$/.test(name);
        const validate=()=>{
          const allow=domains('allow'),deny=domains('deny');
          const bad=list=>list.length>64 || !list.every(domainOK);
          const clash=allow.some(a=>deny.includes(a));
          const long=allow.join(',').length+deny.join(',').length>3000;
          allowField.setAttribute('aria-invalid',String(bad(allow)||clash||long));
          denyField.setAttribute('aria-invalid',String(bad(deny)||clash||long));
          hint.textContent=clash ? t('Un domaine apparaît dans les deux listes.','A domain appears on both lists.') :
            long ? t('Limite de 3 000 caractères au total.','Maximum 3,000 characters combined.') :
            bad(allow)||bad(deny) ? t('Jusqu’à 64 domaines publics par liste, sans URL ni joker (127 caractères ASCII par domaine).',
              'Up to 64 public domains per list, without URLs or wildcards (127 ASCII characters each).') : '';
          save.disabled=!!pending || !!hint.textContent;
        };
        const field=key=>{
          const el=node('textarea',{id:'uw-shield-'+key,rows:3,autocomplete:'off',spellcheck:false,autocapitalize:'none',
            maxlength:3064,'aria-describedby':'uw-shield-validation'});
          el.disabled=!!pending;
          el.value=d[key];
          el.addEventListener('input',()=>{ d[key]=el.value; d.dirty=true; validate(); });
          return el;
        };
        const toggle=(key,label)=>{
          const b=action(label,()=>{ d[key]=!d[key]; d.dirty=true; paint(); },
            {id:'uw-shield-'+key,'aria-pressed':String(d[key])});
          b.disabled=!!pending;
          return b;
        };
        const allowField=field('allow'),denyField=field('deny');
        validate();
        settings.append(note(t('Domaines personnalisés · un par ligne. Les exceptions autorisent également les sous-domaines.',
          'Custom domains · one per line. Exceptions also allow subdomains.')),
          grid(node('label',{'class':'uw-shield-domains'},t('Toujours autoriser','Always allow'),allowField),
            node('label',{'class':'uw-shield-domains'},t('Bloquer','Block'),denyField)),hint,
          box('flex uw-shield-switches',toggle('auto',t('Mise à jour quotidienne','Daily updates')),toggle('history',t('Historique local','Local history'))),
          box('privacy-notice',t('Listes HaGeZi via GitHub, environ 2 à 4 Mo par téléchargement, y compris au redémarrage si Shield est actif. L’historique facultatif conserve temporairement les requêtes DNS en RAM. Les statistiques disparaissent au redémarrage.',
            'HaGeZi lists via GitHub, about 2 to 4 MB per download, including at startup when Shield is enabled. Optional history temporarily logs DNS queries in RAM. Statistics are cleared on reboot.')));
      }
      settings.appendChild(line(save,d.dirty && !pending?action(t('Annuler','Cancel'),()=>{ d.dirty=false; readShield(); },{id:'uw-shield-cancel'}):null));
      return [overview,settings,s.active && s.history && !advanced ? shieldHistory(s.stats) : null,
        s.active && s.history && !advanced ? line(control('clear',t('Effacer l’historique','Clear history'),
          t('Effacer les statistiques et le journal DNS temporaire ?','Clear statistics and the temporary DNS log?'))) : null];
    }
    let privateInbox=null, inboxEpoch=0, inboxPending=false, inboxFailure=false;
    function forgetInbox() {
      ++inboxEpoch;
      privateInbox=null;
      inboxPending=inboxFailure=false;
    }
    async function readInbox() {
      if (tab!=='sms' || inboxPending || simulation || !page.isConnected) return;
      forgetInbox();
      const epoch=inboxEpoch;
      inboxPending=true;
      paint();
      try {
        const data=await rpc.declare({object:'telstra-cell',method:'inbox'})();
        if (!Array.isArray(data?.messages)) throw new Error();
        if (epoch===inboxEpoch && page.isConnected) privateInbox=data;
      } catch {
        if (epoch===inboxEpoch) inboxFailure=true;
      } finally {
        if (epoch===inboxEpoch) {
          inboxPending=false;
          if (page.isConnected) paint();
        }
      }
    }
    function smsView() {
      const sms = snapshot.sms || {}, msgs = privateInbox?.messages || [];
      const win = consoleReady('rat');
      const countText = counter(sms.used) ? (sms.used + (counter(sms.total) ? ' / ' + sms.total : '') + ' SMS') : missing;
      return [
        block(t('Boîte SMS opérateur','Carrier SMS inbox'),
          line(box('hero', countText),
            Object.assign(action(privateInbox ? t('Recharger','Reload') : t('Afficher les SMS','Show messages'),
              readInbox, {id:'uw-sms-refresh'}), {disabled:inboxPending || simulation})),
          node('div', {'class':'uw-privacy-notice', role:'note'},
            t('La lecture peut marquer les SMS comme lus. Le tableau de bord efface leur contenu en quittant cet onglet et les exclut des exports CSV.',
              'Opening messages may mark them as read. The dashboard clears them when you leave this tab and excludes them from CSV exports.')),
          !privateInbox ? note(inboxFailure ? t('Lecture impossible. Vérifie les permissions et la disponibilité du modem.', 'Cannot read messages. Check permissions and modem availability.') :
            inboxPending ? t('Lecture en cours…','Loading…') : t('Contenu masqué','Messages hidden')) :
          msgs.length ? box('rows', ...msgs.map(m => node('article', {'class':'uw-sms-item' + (m.unread ? ' uw-sms-unread' : ''), id:'uw-sms-msg-'+m.id},
            line(node('strong', {}, clean(m.sender)), box('muted', clean(m.timestamp))),
            node('p', {'class':'uw-sms-body'}, cleanText(m.text, 240)),
            line(box('label', '#' + m.id),
              Object.assign(action(t('Supprimer','Delete'), () => sendAction('sms-del:'+m.id), {id:'uw-sms-del-'+m.id}), {disabled: !win || sending})))))
            : note(t('Aucun SMS stocké sur la carte SIM.', 'No SMS stored on the SIM card.')),
          !win && msgs.length ? lockedCard() : null)
      ].filter(Boolean);
    }
    // Never hash eMMC from a periodic poll. Discard a snapshot on navigation.
    async function readSlots(hashes) {
      if (tab!=='system' || uiMode!=='expert' || simulation || slots.loading) return;
      const epoch=slots.epoch;
      slots.loading=true; slots.data=null; slots.error='';
      paint();
      try {
        const data=await rpc.declare({object:'ultra-slots',method:hashes?'fingerprints':'status'})();
        if (epoch!==slots.epoch) return;
        const entry=v=>Array.isArray(v) && v.length===4 && v.every((x,i)=>
          Number.isInteger(x) && x>=0 && x<=[15,3,1,1][i]);
        const digest=v=>typeof v==='string' && /^[0-9a-f]{64}$/.test(v);
        if (data?.active!=='A' || !entry(data.a) || !entry(data.b) ||
            typeof data.readonly_b!=='boolean' || (hashes && (!digest(data.boot_a)||!digest(data.boot_b)))) {
          slots.error=['target','layout','record','changed','digest'].includes(data?.error)?data.error:'unavailable';
          return;
        }
        slots.data={...data, hashes, now:Date.now()};
      } catch (e) {
        if (epoch===slots.epoch) slots.error='unavailable';
      } finally {
        slots.loading=false;
        if (tab==='system' && page.isConnected) paint();
      }
    }
    function slotPanel(sys) {
      const d=slots.data;
      const errors={
        target:t('Démarrage sur A non confirmé.','Boot from A could not be confirmed.'),
        layout:t('Partitions ou montage de A inattendus.','Unexpected partitions or A mount.'),
        record:t('Enregistrement misc illisible ou inconnu.','Unknown or unreadable misc record.'),
        changed:t('L’enregistrement misc a changé. Relisez les emplacements.','The misc record changed. Read the slots again.'),
        digest:t('Calcul des empreintes interrompu.','Fingerprint calculation interrupted.'),
        unavailable:t('Lecture indisponible. Vérifiez vos droits LuCI.','Unable to read slots. Check LuCI permissions.')
      };
      const controls=box('flex',...[
        ['status',t('Lire les emplacements','Read slots')],
        ['fingerprints',t('Calculer les SHA-256 de démarrage','Calculate boot SHA-256 hashes')]
      ].map(([id,label])=>{
        const button=action(label,()=>readSlots(id==='fingerprints'),{id:'uw-slots-'+id});
        button.disabled=slots.loading || simulation;
        return button;
      }));
      const detail=(slot,row)=>box('rows',title(slot),rows([
        [t('Priorité','Priority'),row[0]],
        [t('Essais restants','Tries left'),row[2]?t('Non décomptés','Not counted'):row[1]],
        [t('Succès enregistré','Success flag'),row[2]?t('Oui','Yes'):t('Non','No')]
      ]));
      const mismatch=d && sys.slot && sys.slot!==d.active;
      return block(t('Emplacements A/B','A/B slots'),
        note(t('Lecture seule. Le calcul facultatif lit 64 Mio sur l’eMMC. Gardez ces empreintes privées.',
          'Read only. Optional hashing reads 64 MiB from eMMC. Keep these fingerprints private.')),
        controls,
        node('div',{role:'status'},simulation?t('Indisponible en simulation.','Unavailable in simulation.'):
          slots.loading?t('Lecture en cours…','Reading…'):slots.error?errors[slots.error]:
          mismatch?errors.target:d?t('A actif · relevé à ','A active · snapshot at ')+time(d):''),
        d && !mismatch ? grid(detail('A',d.a),detail('B',d.b)) : null,
        d && !mismatch ? box(d.readonly_b?'muted':'warn',d.readonly_b?
          t('Partitions de secours B en lecture seule.','B recovery partitions are read-only.'):
          t('Protection en écriture de B non confirmée.','Write protection for B is unconfirmed.')) : null,
        d && !mismatch && d.hashes ? rows(['boot_a','boot_b'].map(key=>[key,box('digest',d[key])])) : null,
        d ? note(t('Les indicateurs de misc et les empreintes ne garantissent pas un prochain démarrage.',
          'Neither the misc flags nor these fingerprints guarantee a successful next boot.')) : null);
    }
    function advanced(sys,g) {
      const dmzInfo = snapshot.dmz || {}, schedInfo = snapshot.schedule || {}, wifiInfo = snapshot.wifi || {};
      const perf = snapshot.perf || {}, wanInfo = snapshot.wan || {}, rt = snapshot.radioTrial || {};
      const perfReady = (rt.kind==='perf' || rt.kind==='radio') && typeof rt.window==='string' && /^[a-f0-9]{32}$/.test(rt.window) && !rt.state;
      if (tab==='wifi') {
        const curSsid = clean(wifiInfo.ssid) !== missing ? clean(wifiInfo.ssid) : 'UltraWRT-5G';
        if (!wifiSsidDraft) wifiSsidDraft = curSsid;
        if (wifiCountryDraft == null) wifiCountryDraft = /^[A-Z]{2}$/.test(wifiInfo.country || '') ? wifiInfo.country : 'CH';
        const ssidIn = node('input', {id:'uw-wifi-ssid', placeholder:'UltraWRT-5G', maxlength:32, autocomplete:'off'});
        ssidIn.value = wifiSsidDraft;
        ssidIn.addEventListener('input', () => { wifiSsidDraft = ssidIn.value; wifiApply.disabled = wifiLocked(); });
        const passIn = node('input', {id:'uw-wifi-pass', type:'password', placeholder:t('Mot de passe Wi-Fi (8 à 63 caractères)','Wi-Fi passphrase (8–63 characters)'), maxlength:63, autocomplete:'new-password'});
        passIn.value = wifiPassDraft;
        passIn.addEventListener('input', () => { wifiPassDraft = passIn.value; wifiApply.disabled = wifiLocked(); });
        const encHex = s => Array.from(new TextEncoder().encode(s)).map(b => b.toString(16).padStart(2,'0')).join('');
        const wifiLocked = () => {
          const sBytes = new TextEncoder().encode(wifiSsidDraft.trim()).length;
          const pBytes = new TextEncoder().encode(wifiPassDraft).length;
          return sending || sBytes < 1 || sBytes > 32 || pBytes < 8 || pBytes > 63 ||
            /[\u0000-\u001f\u007f]/.test(wifiSsidDraft + wifiPassDraft);
        };
        const countries = ['CH','FR','BE','DE','IT','ES'];
        const countryBtns = box('flex', ...countries.map(cc =>
          action((wifiCountryDraft===cc?'✓ ':'')+cc, () => { wifiCountryDraft=cc; paint(); }, {id:'uw-wifi-cc-'+cc, 'aria-pressed':String(wifiCountryDraft===cc)})));
        const wifiApply = action(t('Activer / Enregistrer le Wi-Fi (5 GHz + 2,4 GHz)','Enable / Save Wi-Fi (5 GHz + 2.4 GHz)'), () => {
          if (wifiLocked() || !window.confirm(t('Enregistrer le Wi-Fi « ','Save Wi-Fi "')+wifiSsidDraft.trim()+t(' » et le relancer ? Les appareils connectés en Wi-Fi seront coupés quelques secondes.','" and restart it? Devices on Wi-Fi will drop for a few seconds.'))) return;
          return saveWifi('on:'+wifiCountryDraft+':'+encHex(wifiSsidDraft.trim())+':'+encHex(wifiPassDraft));
        }, {id:'uw-wifi-apply', class:'uw-submit'});
        wifiApply.disabled = wifiLocked();
        const wifiOff = action(t('Couper le Wi-Fi','Disable Wi-Fi'), () => {
          if (!window.confirm(t('Couper le Wi-Fi ? Il faudra un câble ou une autre connexion au modem pour le rallumer.','Turn Wi-Fi off? You will need a cable or another connection to the modem to turn it back on.'))) return;
          return saveWifi('off');
        }, {id:'uw-wifi-off'});
        wifiOff.disabled = sending || wifiInfo.enabled === false;
        const easyWifi = block(t('Wi-Fi 6 Facile (1 clic)','Easy Wi-Fi 6 (1-click)'),
          line(box('muted', wifiInfo.enabled === true ? t('Wi-Fi actif · SSID : ','Wi-Fi active · SSID: ') + curSsid : t('Wi-Fi actuellement coupé','Wi-Fi currently off')),
            box('badge', wifiInfo.enabled === true ? t('Activé','Enabled') : t('Désactivé','Disabled'))),
          note(t('Configure automatiquement les deux bandes Wi-Fi 6 (5 GHz rapide + 2,4 GHz longue portée) en WPA2/WPA3 sécurisé.',
            'Automatically configures both Wi-Fi 6 bands (fast 5 GHz + long-range 2.4 GHz) with WPA2/WPA3 security.')),
          node('label', {'class':'uw-label', 'for':'uw-wifi-ssid'}, t('Nom du réseau Wi-Fi (SSID)','Wi-Fi network name (SSID)')),
          ssidIn,
          node('label', {'class':'uw-label', 'for':'uw-wifi-pass'}, t('Mot de passe (8 caractères minimum)','Passphrase (8 chars minimum)')),
          passIn,
          node('label', {'class':'uw-label'}, t('Pays (canaux autorisés)','Country (allowed channels)')),
          countryBtns,
          line(wifiApply, wifiOff),
          sending ? note(t('Enregistrement…','Saving…')) :
          wifiResult==='applied' ? note(t('Réglage enregistré. Le Wi-Fi redémarre, comptez quelques secondes.','Saved. Wi-Fi is restarting, allow a few seconds.')) :
          wifiResult==='error' ? box('warn',t('Réglage refusé par le modem. Vérifiez les champs puis réessayez.','The modem refused the settings. Check the fields and try again.')) :
          wifiResult==='lost' ? box('warn',t('Pas de réponse du modem. Si vous étiez en Wi-Fi, reconnectez-vous puis actualisez pour vérifier l’état.','No reply from the modem. If you were on Wi-Fi, reconnect then refresh to check the state.')) : null);
        const wifiProInfo = expertBlock('Wi-Fi · 2,4 / 5 GHz',note(t('Vérifiez le pays réel, les canaux autorisés et la sécurité dans LuCI. Un réseau invité nécessite aussi une zone pare-feu distincte.',
          'Check the actual country, permitted channels and security in LuCI. Guest access also requires a separate firewall zone.')));
        const wifiProLinks = links([['network/wireless',t('Radios, canaux, sécurité et clients','Radios, channels, security and clients')],
          ['status/channel_analysis',t('Analyse des canaux','Channel analysis')],
          ['status/realtime/wireless',t('Signal des stations','Station signal')],
          ['network/firewall',t('Zones du pare-feu','Firewall zones')]]);
        wifiProLinks.setAttribute('class','uw-block uw-expert-only');
        return [easyWifi, wifiProInfo, wifiProLinks].filter(Boolean);
      }
      if (tab==='lan') {
        const curDmzIp = typeof dmzInfo.target_ip==='string' ? dmzInfo.target_ip : '';
        if (dmzMode == null) dmzMode = curDmzIp ? 'dmz' : 'router';
        if (!dmzIpDraft && curDmzIp) dmzIpDraft = curDmzIp;
        const dmzIpIn = node('input', {id:'uw-bridge-ip', placeholder:'192.168.1.2', maxlength:15, autocomplete:'off'});
        dmzIpIn.value = dmzIpDraft;
        dmzIpIn.addEventListener('input', () => { dmzIpDraft = dmzIpIn.value; dmzApply.disabled = dmzLocked(); });
        const dmzIpOk = () => /^(10|192\.168|172\.(1[6-9]|2[0-9]|3[01]))\.([0-9]{1,3}\.)?[0-9]{1,3}\.[1-9][0-9]{0,2}$/.test(dmzIpDraft.trim()) &&
          /^([1-9][0-9]{0,2}\.){3}[1-9][0-9]{0,2}$/.test(dmzIpDraft.trim()) &&
          dmzIpDraft.trim().split('.').every((x,i)=>Number(x)<=(i===3?254:255));
        const dmzApply = action(t('Appliquer le mode','Apply mode'),
          () => sendAction(dmzMode==='dmz' ? 'dmz:'+dmzIpDraft.trim() : 'dmz:0'), {id:'uw-bridge-apply', class:'uw-submit'});
        const dmzLocked = () => !perfReady || sending || (dmzMode==='dmz' && !dmzIpOk());
        dmzApply.disabled = dmzLocked();
        const dmzCard = block(t('Redirection IPv4 (DMZ)','IPv4 forwarding (DMZ)'),
          line(box('muted', curDmzIp ? t('DMZ configurée vers ','DMZ configured for ') + clean(curDmzIp) : t('Mode routeur standard (NAT)','Standard router mode (NAT)')),
            box('badge', curDmzIp ? 'DMZ' : 'NAT')),
          note(t('Le NAT reste actif. La DMZ redirige le trafic IPv4 entrant reçu du WAN vers un appareil du LAN, ce qui peut exposer ses services. L’opérateur peut bloquer les connexions entrantes.',
            'NAT stays enabled. DMZ forwards incoming IPv4 traffic received from the WAN to one LAN device and may expose its services. Your carrier may block incoming connections.')),
          box('flex',
            action((dmzMode==='router'?'✓ ':'')+t('Routeur standard (NAT)','Standard router (NAT)'), ()=>{dmzMode='router';paint();}, {id:'uw-bridge-router','aria-pressed':String(dmzMode==='router')}),
            action((dmzMode==='dmz'?'✓ ':'')+'DMZ', ()=>{dmzMode='dmz';paint();}, {id:'uw-bridge-dmz','aria-pressed':String(dmzMode==='dmz')})),
          dmzMode==='dmz' ? dmzIpIn : null,
          dmzApply,
          perfReady ? null : lockedCard());
        return [dmzCard, interfaces(sys),
          links([['network/network',t('Interfaces, VLAN et IPv6','Interfaces, VLANs and IPv6')],
            ['network/dhcp',t('DHCP et réservations IP','DHCP and IP reservations')],['network/dns','DNS'],
            ['network/firewall',t('Pare-feu','Firewall')],['network/firewall/forwards',t('Redirections','Port forwarding')],
            ['status/overview',t('Baux et clients','Leases and clients')]])];
      }
      const marker = value => value === true ? t('Présent','Present') :
        value === false ? t('Absent','Absent') : missing;
      const sendSysAction = sendAction;
      const profLabels = {
        balanced: t('Équilibré (IRQ + RFS/XPS + BBR + fq_codel)','Balanced (IRQ + RFS/XPS + BBR + fq_codel)'),
        throughput: t('Débit max (Flow Offload + BBR + fq_codel)','Max throughput (Flow Offload + BBR + fq_codel)'),
        lowlatency: t('Latence min (CAKE anti-bufferbloat + BBR)','Low latency (CAKE anti-bufferbloat + BBR)'),
        default: t('Standard','Default')
      };
      const sendPerf = (pName) => {
        const cleanK = /^(0|[1-9][0-9]{2,6})$/.test(cakeKbit.trim()) ? ':'+cakeKbit.trim() : '';
        sendSysAction('perf:'+pName+(pName==='lowlatency'?cleanK:''));
      };
      const cakeIn = node('input',{id:'uw-cake-kbit',placeholder:t('Plafond upload CAKE kbit/s (optionnel, ex. 80000)','Optional CAKE upload kbit/s (e.g. 80000)'),maxlength:7,autocomplete:'off'});
      cakeIn.value = cakeKbit;
      cakeIn.addEventListener('input',()=>{ cakeKbit=cakeIn.value; });
      const perfBtns = box('flex', ...['balanced','throughput','lowlatency'].map(pName => {
        const lbl = pName==='balanced'?t('Équilibré','Balanced'):pName==='throughput'?t('Débit max','Max throughput'):t('Latence min (CAKE)','Low latency (CAKE)');
        const b = action((perf.profile===pName?'✓ ':'')+lbl, ()=>sendPerf(pName), {id:'uw-perf-'+pName,'aria-pressed':String(perf.profile===pName)});
        b.disabled = !perfReady || sending;
        return b;
      }));
      const curTtl = [64,65,128].includes(perf.ttl_fix) ? perf.ttl_fix : 0;
      const ttlBtns = box('flex', ...[[0,t('TTL désactivé','TTL off')],[64,'TTL 64'],[65,'TTL 65'],[128,'TTL 128']].map(([tv,lbl])=>{
        const b = action((curTtl===tv?'✓ ':'')+lbl, ()=>sendSysAction('ttl:'+tv), {id:'uw-ttl-'+tv,'aria-pressed':String(curTtl===tv)});
        b.disabled = !perfReady || sending;
        return b;
      }));
      const benchIn = node('input',{id:'uw-bench-probe',placeholder:'1.1.1.1',maxlength:15,autocomplete:'off'});
      benchIn.value = benchProbe;
      benchIn.addEventListener('input',()=>{ benchProbe=benchIn.value; });
      const okBenchIp = /^([1-9][0-9]{0,2}[.]){3}[0-9]{1,3}$/.test(benchProbe.trim());
      const benchBtn = action(t('Lancer benchmark latence','Run latency benchmark'), ()=>sendSysAction('bench:'+benchProbe.trim()), {id:'uw-bench-run'});
      benchBtn.disabled = !perfReady || sending || !okBenchIp;
      const bRes = perf.bench || null;
      const benchSummary = bRes ? rows([
        [t('Note latence / bufferbloat','Latency / bufferbloat grade'), bRes.grade + (bRes.profile ? ' (' + clean(bRes.profile) + ')' : '')],
        [t('Latence min / moy / p95 / max','Latency min / avg / p95 / max'),
          fmt(bRes.min_ms,'ms') + ' / ' + fmt(bRes.avg_ms,'ms') + ' / ' + fmt(bRes.p95_ms,'ms') + ' / ' + fmt(bRes.max_ms,'ms')],
        [t('Gigue (jitter) / perte','Jitter / loss'), fmt(bRes.jitter_ms,'ms') + ' / ' + fmt(bRes.loss_pct,'%')],
        [t('Profil recommandé','Recommended profile'),
          bRes.recommendation==='lowlatency' ? t('Latence min (CAKE)','Low latency (CAKE)') :
          bRes.recommendation==='throughput_or_balanced' ? t('Débit max ou Équilibré','Max throughput or Balanced') : clean(bRes.recommendation)]
      ]) : note(t('Aucun benchmark enregistré depuis le démarrage.','No benchmark recorded since boot.'));
      const sModeCur = ['reconnect','reboot'].includes(schedInfo.mode) ? schedInfo.mode : 'off';
      const sHourCur = Number.isInteger(schedInfo.hour) ? schedInfo.hour : 4;
      if (schedModeDraft == null) schedModeDraft = sModeCur;
      if (schedHourDraft == null) schedHourDraft = sHourCur;
      const schedApply = action(t('Enregistrer la planification','Save schedule'),
        () => sendSysAction('schedule:'+schedModeDraft+':'+schedHourDraft), {id:'uw-sched-apply', class:'uw-submit'});
      schedApply.disabled = !perfReady || sending;
      const schedCard = block(t('Maintenance planifiée (nuit)','Scheduled maintenance (night)'),
        line(box('muted', sModeCur==='off' ? t('Désactivée','Disabled') : (sModeCur==='reconnect'?t('Reconnexion WAN','WAN reconnect'):t('Redémarrage','Reboot'))+' · '+String(sHourCur).padStart(2,'0')+':00'),
          box('badge', sModeCur==='off' ? t('Arrêt','Off') : String(sHourCur).padStart(2,'0')+':00')),
        box('flex', ...[['off',t('Désactivé','Disabled')],['reconnect',t('Reconnexion douce','Soft reconnect')],['reboot',t('Redémarrage complet','Full reboot')]].map(([m,lbl])=>
          action((schedModeDraft===m?'✓ ':'')+lbl, ()=>{schedModeDraft=m;paint();}, {id:'uw-sched-'+m,'aria-pressed':String(schedModeDraft===m)}))),
        schedModeDraft!=='off' ? box('flex', ...[2,3,4,5].map(h=>
          action((schedHourDraft===h?'✓ ':'')+String(h).padStart(2,'0')+':00', ()=>{schedHourDraft=h;paint();}, {id:'uw-sched-h-'+h,'aria-pressed':String(schedHourDraft===h)}))) : null,
        schedApply,
        perfReady ? null : note(t('Verrouillé : voir l’encadré ci-dessus.','Locked: see the box above.')));
      const extraTemps = [...g[5][1]];
      if (snapshot.temps?.md_4g != null) extraTemps.push(['Modem 4G', fmt(snapshot.temps.md_4g,'°C')]);
      if (snapshot.temps?.md_5g != null) extraTemps.push(['Modem 5G', fmt(snapshot.temps.md_5g,'°C')]);
      const sysVersions = grid(block(t('Versions et démarrage','Versions and boot'),rows([['UltraWRT',clean(sys.image)],['OpenWrt',clean(sys.release)],['Linux',clean(sys.kernel)],
          [t('Emplacement actif','Active slot'),['A','B'].includes(sys.slot) ? sys.slot : missing],
          [t('Témoin bootguard','Bootguard marker'),marker(sys.bootguard)],
          [t('Témoin plateforme','Platform marker'),marker(sys.platform)],
          ['RAM',mb(sys.memory_total)],[t('Stockage /overlay','Storage /overlay'),mb(sys.storage_total)]])),
          block(g[5][0],rows(extraTemps)));
      sysVersions.setAttribute('class','uw-grid uw-expert-only');
      const sysLinks = links([['status/logs',t('Journaux','Logs')],['status/processes',t('Processus','Processes')],
          ['system/startup',t('Services au démarrage','Startup services')],
          ['system/package-manager',t('Gestionnaire de paquets','Package manager')]]);
      sysLinks.setAttribute('class','uw-block uw-expert-only');
      cakeIn.setAttribute('class','uw-expert-only');
      return [
        sysVersions,
        uiMode==='expert' ? slotPanel(sys) : null,
        block(t('Performances & optimisation','Performance & tuning'),rows([
          [t('Profil actif','Active profile'), profLabels[perf.profile] || clean(perf.profile)],
          [t('Congestion TCP','TCP congestion'), clean(perf.tcp_cc)],
          [t('File WAN (qdisc)','WAN qdisc'), clean(perf.qdisc)],
          ['Flow Offloading', perf.flow_offload===true ? t('Activé','Enabled') : perf.flow_offload===false ? t('Désactivé','Disabled') : missing],
          ['RFS (rps_sock_flow_entries)', fmt(perf.rfs)],
          [t('TTL / Hop Limit (nftables)','TTL / Hop Limit (nftables)'), curTtl ? String(curTtl) : t('Désactivé','Off')],
          ['MTU WAN', fmt(wanInfo.mtu)],
          [t('Paquets perdus WAN (RX / TX)','WAN dropped packets (RX / TX)'),
            counter(wanInfo.rx_dropped) && counter(wanInfo.tx_dropped) ? (wanInfo.rx_dropped + ' / ' + wanInfo.tx_dropped) : missing]
        ]), perfBtns, cakeIn, box('uw-expert-only', ttlBtns),
        line(benchIn, benchBtn), benchSummary,
        perfReady ? null : lockedCard()),
        schedCard,
        hardware(sys,snapshot.temps),
        sysLinks,
        note(t('Ne flashez pas le modem avec la mise à jour générique LuCI. Consultez le guide de récupération UltraWRT.',
          'Do not flash the modem with the generic LuCI updater. See the UltraWRT recovery guide.'))
      ];
    }
    function paint() {
      const focus = document.activeElement;
      const restore = focus && focus.id && panel.contains(focus);
      refresh.disabled = busy;
      status.textContent = busy ? t('Lecture du modem…','Reading modem…') :
        !snapshot ? t('Lecture indisponible. Vérifiez le service cellulaire et les droits de consultation.',
          'Reading unavailable. Check the cellular service and read permissions.') :
        failCount > 0 ? t('Lecture temporairement indisponible — dernière lecture à ','Temporarily unavailable — last read at ')+time(latest) :
        t('Dernière lecture à ','Last read at ')+time(latest);
      if (tab==='captures') {
        panel.replaceChildren(...captureView());
        const strip=panel.querySelector?.('.uw-slots'), chosen=strip?.querySelector('[aria-current=step]');
        if (chosen) strip.scrollLeft=chosen.offsetLeft-strip.offsetLeft-(strip.clientWidth-chosen.offsetWidth)/2;
        if (restore) document.getElementById(focus.id)?.focus({preventScroll:true});
        return;
      }
      if (!snapshot && tab!=='shield') { panel.replaceChildren(); return; }
      const g = fiche(snapshot,lang), sys = snapshot?.system || {};
      const sections = tab==='shield' ? shieldView() : tab==='home' ? overview(snapshot,g,sys) :
        tab==='mobile' ? mobile(snapshot,g) :
        tab==='tune' ? tune(snapshot) :
        tab==='place' ? position() :
        tab==='stats' ? stats() :
        tab==='sms' ? smsView() : advanced(sys,g);
      panel.replaceChildren(...sections.filter(Boolean));
      if (restore) {
        const next = document.getElementById(focus.id);
        if (next) {
          next.focus({preventScroll:true});
          if (['uw-name','uw-apn-input','uw-bridge-ip','uw-cake-kbit','uw-bench-probe','uw-wifi-ssid','uw-wifi-pass','uw-shield-allow','uw-shield-deny'].includes(next.id))
            next.setSelectionRange(focus.selectionStart,focus.selectionEnd);
        }
      }
    }
    function addUsage(group, key, old) {
      if (group.key !== key) group = {key};
      if (key === old) {
        for (const k of ['rx','tx']) {
          const bytes = latest[k+'Delta'];
          if (counter(bytes)) group[k] = (group[k] || 0) + bytes;
        }
      }
      return group;
    }
    async function read(manual = false) {
      if (tab==='shield') return readShield();
      if (busy || tab==='captures') return;
      busy = true;
      refresh.disabled = true;
      lastRead = performance.now();
      if (!snapshot) paint();
      try {
        const s = await statusMobile();
        if (!s || s.error || ![s.modem,s.network,s.wan].every(x=>x && typeof x === 'object' && !Array.isArray(x))) throw Error();
        failCount = 0;
        latest = sample(s,previous,Date.now(),performance.now());
        const d = new Date(latest.now), old = new Date(previous ? previous.now : NaN);
        today = addUsage(today,d.toDateString(),old.toDateString());
        const key = date => date.getFullYear()*12 + date.getMonth();
        month = addUsage(month,key(d),key(old));
        if (latest.adjacent && previous.up===true && latest.up===false) {
          drops.unshift({now:latest.now});
          if (drops.length > 12) drops.pop();
        }
        history.push(latest);
        if (history.length > limit) history.shift();
        if (['restored','restore_failed','link_unverified','failed'].includes(s.radioTrial?.state)) outcome=s.radioTrial.state;
        if (snapshot?.radioTrial?.window!==s.radioTrial?.window && s.radioTrial?.window) outcome='';
        snapshot = s;
        previous = latest;
      } catch (e) {
        failCount++;
        previous = null;
        if (manual || !snapshot || failCount >= 3) {
          review=''; selected=null; cellKey=''; ratChoice=null; snapshot = null;
        }
      } finally {
        busy = false;
        paint();
      }
    }
    function tick() {
      if (!page.isConnected) { poll.remove(tick); return; }
      if (document.hidden) { previous = null; return; }
      if (live && performance.now()-(tab==='shield'?shield.lastRead:lastRead) >= 9500) return read(false);
    }
    header();
    if (tab==='captures' && exampleCapture) loadCapture(null);
    read().then(()=>{ if (page.isConnected) poll.add(tick,10); });
    return page;
  },
  handleSaveApply:null, handleSave:null, handleReset:null
});
