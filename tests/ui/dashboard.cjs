// SPDX-License-Identifier: GPL-2.0-only
// Run with Node and Playwright. No HTTP server, modem or Internet access needed.
'use strict';
const { chromium } = require('playwright');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const source = fs.readFileSync(path.join(__dirname,
  '../../integration/racine/www/luci-static/resources/view/telstra/cellular.js'), 'utf8');

(async () => {
  const browser = await chromium.launch({executablePath: process.env.CHROMIUM || undefined,
    args:['--disable-background-networking','--disable-component-update','--disable-sync','--host-resolver-rules=MAP * ~NOTFOUND']});
  try {
    const page = await browser.newPage({offline:true,colorScheme:'light',reducedMotion:'reduce'});
    page.setDefaultTimeout(5000);
    const errors = [];
    page.on('pageerror',e=>errors.push(e.message));
    await page.route('**/*', route => {
      if (route.request().url() === 'http://localhost/demo') return route.fulfill({
        contentType:'text/html',body:'<!doctype html><html lang="fr"><meta charset="utf-8"><body><div style="font:600 14px system-ui;text-align:center;padding:8px;background:#fff1bc;color:#422">SIMULATION · Données fictives · Mock RPC</div><main id="view"></main></body></html>'
      });
      errors.push('Unexpected network request');
      return route.abort();
    });
    await page.goto('http://localhost/demo');
    if (process.env.LUCI_CSS) await page.addStyleTag({path:process.env.LUCI_CSS});
    await page.evaluate(code=>{
      const view = {extend:x=>x};
      const ui = {menu:{load: async()=>({children:{admin:{satisfied:true,children:{
        network:{satisfied:true,children:{wireless:{satisfied:true},network:{satisfied:true},firewall:{satisfied:false}}},
        system:{satisfied:true,children:{startup:{satisfied:true}}}
      }}}})}};
      const L = {resolveDefault:(value,def)=>value.catch(()=>def),url:(...parts)=>'/'+parts.join('/')};
      const poll = {add:fn=>{window.tick=fn;},remove:()=>{}};
      let n=0;
      Object.defineProperty(performance,'now',{value:()=>10000*n});
      const base=Date.now();
      Date.now=()=>base+10000*n;
      window.sent=[];
      window.shield={enabled:true,active:true,profile:'standard',auto:true,history:true,allow:'shop.example.org',deny:'',
        rules:8231,updated:Math.floor(base/1000),paused:0,error:'',busy:false,adguard:'absent',
        stats:{total:32,top:[['ads.example.org',20],['other.example.org',12]],hourly:Array.from({length:24},(_,i)=>i%3),daily:Array.from({length:30},(_,i)=>i%2)}};
      window.slotReads=[];
      const rpc={declare:spec=>spec.object==='ultra-slots'?async()=>{
        window.slotReads.push(spec.method);
        return {active:'A',a:[15,2,1,1],b:[14,2,1,1],readonly_b:true,boot_a:'e'.repeat(64),boot_b:'f'.repeat(64)};
      }:spec.object==='ultra-shield'?async()=>{
        if (spec.method!=='status') throw Error('Unexpected Shield write');
        return window.shield;
      }:spec.method==='trial'?async(...args)=>{
        if (spec.object!=='ultra-radio'||spec.params.join()!=='proposal,window') throw Error();
        window.sent.push(args);
        return {queued:true};
      }:async()=>{
        n++;
        return {modem:{sim:'READY',antenna:'internal'},network:{operator:'Réseau test',act:window.sa?11:13,registration:'home network',mode:19},
          radioTrial:{lte:window.changed?[1,3]:[1,3,7,20,28,32],nr:[1,3,28,77,78,79],kind:window.sa?'cell':'bands',window:(window.sa?'b':'a').repeat(32)},
          ecell:window.observations,
          cells:window.lost?[]:[{rat:'4G',pci:501,arfcn:6150,rsrp:-101},{rat:'5G',pci:23,arfcn:647000,rsrp:-94}],
          nr:{band:'n78',pci:567,arfcn:640320,rsrp:-87,rsrq:-12,sinr:15+Math.cos(n),rssi:-74},lte:{band:'B3',pci:66,earfcn:1500,
            rsrp:-94,rsrq:-9,sinr:10+Math.sin(n),rssi:-80,carriers:2,bandwidths:[15,20]},
          system:{cpu_total:n*100,cpu_idle:n*74,slot:'A',release:'25.12.7',kernel:'6.12.122',uptime:n*10+5000,
            image:'612-21-uw4e984ffc',bootguard:true,platform:false,
            memory_total:512e6,memory_available:338e6,storage_total:100e6,storage_free:86e6,clients:5,
            interfaces:[{name:'br-lan',up:true},{name:'ccmni1',up:true}]},
          temps:{soc_max:43,md_rf:39},wan:{up:true,device:'ccmni1',rx_bytes:n*100e6+Math.round(Math.sin(n)*5e7),
            tx_bytes:n*20e6+Math.round(Math.cos(n)*1e7),uptime:10*n+50}};
      }};
      const module=Function('view','rpc','poll','ui','L',code)(view,rpc,poll,ui,L);
      return module.load().then(menu=>document.querySelector('#view').append(module.render(menu)));
    },source);
    const button=name=>page.getByRole('button',{name,exact:true});
    for (let i=0;i<18;i++) await button('Actualiser').click();
    assert.equal(await page.locator('svg.uw-chart').count(),1);
    assert(await page.getByText('26 %',{exact:true}).isVisible());
    const nav = page.locator('.uw-nav button');
    await button('Shield').click();
    await page.locator('#uw-shield-standard').waitFor();
    assert.equal(await page.locator('#uw-shield-adguard').count(),0);
    await page.locator('#uw-mode-expert').click();
    let checks=0;
    for (const width of [320,390,768,1280]) {
      await page.setViewportSize({width,height:900});
      for (const locale of ['en','fr']) {
        await page.locator('select').selectOption(locale);
        for (let i=0;i<11;i++) {
          await nav.nth(i).click();
          if (i===10) await page.locator('#uw-shield-adguard').waitFor();
          if (i===7) {
            await page.locator('#uw-slots-fingerprints').click();
            await page.locator('.uw-digest').first().waitFor();
            assert.equal(await page.locator('.uw-digest').count(),2);
          }
          const total = await page.evaluate(()=>document.documentElement.scrollWidth);
          assert(total<=width,locale+' @ '+width+', panel '+i+' overflow: '+total);
          assert(!/NaN|undefined|null/.test(await page.locator('.uw-panel').innerText()));
          if (i===7) {
            const text = await page.locator('.uw-panel').innerText();
            assert(text.includes('612-21-uw4e984ffc'));
            assert(text.includes(locale==='fr'?'Présent':'Present') && text.includes('Absent'));
          }
          if (process.env.UI_SHOTS && (i<=3 || i===7 || i===10) && [390,1280].includes(width))
            await page.screenshot({path:path.join(process.env.UI_SHOTS,'uw-'+width+'-'+i+(locale==='fr'?'':'-en')+'.png'),fullPage:true});
          checks++;
        }
        await page.locator('.uw-top button').click();
      }
    }
    assert.deepEqual(await page.evaluate(()=>window.slotReads),Array(8).fill('fingerprints'));
    await page.locator('#uw-shield-daily').click();
    assert.equal(await page.locator('.uw-shield-chart > span').count(),30);
    const allow=page.locator('#uw-shield-allow');
    await allow.fill('untrusted.example.org');
    await allow.evaluate(el=>el.setSelectionRange(1,4));
    await button('Actualiser').evaluate(el=>el.click());
    assert.deepEqual(await allow.evaluate(el=>[el===document.activeElement,el.selectionStart,el.selectionEnd,el.value]),
      [true,1,4,'untrusted.example.org']);
    await page.locator('#uw-shield-adguard').click();
    assert(await page.locator('#uw-shield-enable').isDisabled());
    assert.equal(await page.evaluate(()=>Object.values(localStorage).some(v=>v.includes('untrusted.example.org'))),false);
    await button('Placement').focus();
    await page.keyboard.press('Enter');
    await page.locator('#uw-name').fill('<img src=x>');
    await button('Enregistrer ici').click();
    assert(await page.getByText('<img src=x>',{exact:false}).isVisible());
    assert.equal(await page.locator('img').count(),0);
    assert(await button('Enregistrer ici').isDisabled());
    const saved=await page.evaluate(()=>JSON.parse(localStorage.getItem('ultrawrt.places.v1')));
    assert.equal(saved[0].count,6);
    assert.deepEqual(Object.keys(saved[0]).sort(),['count','name','radio','rsrp','rsrq','sinr','spread']);
    page.once('dialog',d=>d.accept());
    await button('Effacer les comparaisons').click();
    assert.equal(await page.evaluate(()=>localStorage.getItem('ultrawrt.places.v1')),null);
    await button('Wi-Fi').click();
    assert.equal(await page.locator('a').count(),1);
    assert.equal(await page.locator('a').getAttribute('href'),'/admin/network/wireless');
    await button('Statistiques').click();
    const download = page.waitForEvent('download');
    await button('Exporter en CSV').click();
    const file = await download;
    assert.equal(file.suggestedFilename(),'ultrawrt.csv');
    const csv=fs.readFileSync(await file.path(),'utf8');
    assert.equal(csv.trim().split('\r\n').length,20);
    assert(!/Réseau test|<img|ccmni/.test(csv));
    await button('Radio').click();
    const submit=page.locator('#uw-radio-submit');
    assert(await submit.isDisabled());
    await page.locator('#uw-observed-lte').click();
    await page.locator('#uw-observed-nr').click();
    await submit.click();
    await button('Annuler').click();
    assert.equal(await page.evaluate(()=>window.sent.length),0);
    await submit.click();
    await submit.click();
    assert.deepEqual(await page.evaluate(()=>window.sent),[['bands:3:78','a'.repeat(32)]]);
    assert(await submit.isDisabled());
    await page.evaluate(()=>{window.changed=true;});
    await button('Actualiser').click();
    assert(await submit.isDisabled());
    assert((await page.locator('.uw-panel').innerText()).includes('masque a changé'));
    await button('Réinitialiser').click();
    await button('Verrouillage de cellule').click();
    await page.locator('#uw-cell-5-647000-23').click();
    assert(await submit.isDisabled()); // NSA, no cell trial permission
    await page.evaluate(()=>{window.sa=true;});
    await button('Actualiser').click();
    assert(await submit.isEnabled());
    await submit.click();
    await page.evaluate(()=>{window.lost=true;});
    await button('Actualiser').click();
    assert(await submit.isDisabled());
    await page.locator('#uw-cell-5-640320-567').click();
    await submit.click();
    await submit.click();
    assert.deepEqual(await page.evaluate(()=>window.sent[1]),['cell:5:640320:567','b'.repeat(32)]);
    assert.equal(await page.evaluate(()=>Object.values(localStorage).some(v=>v.includes('640320'))),false);
    // File input is local. Closing the panel clears aliases and all import data.
    const raw=Buffer.alloc(16+8+376);
    raw.writeUInt16LE(0x4410,10);raw.writeUInt16LE(raw.length-16,14);
    raw.writeUInt16LE(0x10a,16);raw.writeUInt16LE(4,18);raw.writeUInt32LE(2,20);
    raw.writeUInt16LE(0x810b,24);raw.writeUInt16LE(368,26);
    for(const i of [28,212]) {
      raw.write('00101',i+1);raw.writeUInt32LE(987654321,i+8);
      raw.writeUInt32LE(i===28?1:2,i+12);raw.writeUInt32LE(503,i+16);
      raw.writeUInt32LE(639999,i+20);raw.writeUInt32LE(78,i+56);
    }
    raw[212]=1;
    const next=Buffer.from(raw);next[212]=0;next[28]=1;
    const upload=buffer=>page.locator('#uw-capture-file').setInputFiles({
      name:'private-label.bin',mimeType:'application/octet-stream',buffer});
    await button('Captures').click();
    await upload(Buffer.concat([raw,next]));
    await page.locator('#uw-next').click({timeout:2500});
    const panel=page.locator('.uw-panel');
    assert.match(await panel.innerText(),/C02 → C01/);
    assert.match(await panel.innerText(),/Canal et PCI partagés/);
    assert(!/private-label|987654321|00101/.test(await panel.innerText()));
    assert.equal(await page.locator('#uw-radio-submit').count(),0);
    assert.equal(await page.evaluate(()=>Object.values(localStorage).some(x=>x.includes('639999'))),false);
    await page.locator('#uw-jump-0').click();
    await page.locator('#uw-change').click();
    assert.equal(await page.locator('#uw-jump-1').getAttribute('aria-current'),'step');
    await page.locator('#uw-only-serving').click();
    assert.equal(await page.locator('.uw-observation').count(),1);
    await page.locator('#uw-all').click();
    assert.equal(await page.locator('.uw-observation').count(),2);
    const umts=Buffer.alloc(344);
    umts.writeUInt16LE(0x4410,10);umts.writeUInt16LE(328,14);
    umts.writeUInt16LE(0x102,16);umts.writeUInt16LE(4,18);umts.writeUInt32LE(2,20);
    umts.writeUInt16LE(0x103,24);umts.writeUInt16LE(312,26);
    await upload(umts);
    await page.getByText('3G UMTS uniquement').waitFor({timeout:2500});
    assert.equal(await page.locator('.uw-observation').count(),0);
    const carrier=Buffer.alloc(56);
    carrier.writeUInt16LE(0x440b,10);carrier.writeUInt16LE(40,14);
    carrier.writeUInt16LE(0x102,16);carrier.writeUInt16LE(1,18);carrier[20]=1;
    carrier.writeUInt16LE(0x106,24);carrier.writeUInt16LE(24,26);
    carrier.writeUInt16LE(78,36);carrier.writeUInt16LE(66,38);carrier.writeUInt32LE(640000,40);
    await upload(carrier);
    await page.getByText('Porteuses 4G et 5G').waitFor({timeout:2500});
    assert.match(await panel.innerText(),/NR-ARFCN 640000/);
    assert(!/Voisine|Desserte|C01/.test(await panel.innerText()));
    await upload(Buffer.concat([carrier,raw]));
    await page.getByText(/Capture refusée/).waitFor({timeout:2500});
    await upload(Buffer.concat(Array(128).fill(raw)));
    await page.getByText(/Notification 1 \/ 128/).waitFor({timeout:2500});
    await page.locator('#uw-jump-127').click();
    assert(await page.locator('#uw-next').isDisabled());
    assert.equal(await page.locator('#uw-jump-127').getAttribute('aria-current'),'step');
    await upload(raw.subarray(0,50));
    await page.getByText(/Capture refusée/).waitFor({timeout:2500});
    assert(!/639999/.test(await panel.innerText()));
    await upload(raw);
    await page.getByText(/Notification 1 \/ 1/).waitFor({timeout:2500});
    await page.locator('#uw-clear').click();
    assert.match(await panel.innerText(),/Aucune capture/);
    await upload(next);
    await page.getByText(/Notification 1 \/ 1/).waitFor({timeout:2500});
    await button('Mobile').click();
    await button('Captures').click();
    assert.match(await panel.innerText(),/Aucune capture/);
    assert.equal(await page.evaluate(()=>window.sent.length),2);
    await button('Mobile').click();
    await page.evaluate(()=>{window.observations={status:'cells',observations:[
      {rat:'5G',pci:0,arfcn:630000,rsrp:null},{rat:'5G',pci:112,arfcn:630000,rsrp:-92}]}});
    await button('Actualiser').click();
    const list=page.locator('.uw-observation');
    assert.match(await list.first().innerText(),/PCI 112/);
    assert.match(await list.last().innerText(),/PCI 0[\s\S]*RSRP inconnu/);
    await button('Radio').click();
    await page.locator('#uw-mode-cell').click();
    assert.equal(await page.locator('#uw-cell-5-630000-0').count(),0);
    await button('Mobile').click();
    await page.evaluate(()=>{window.observations={status:'umts',observations:[]}});
    await button('Actualiser').click();
    assert.match(await panel.innerText(),/uniquement des entrées 3G UMTS/);
    assert.equal(await list.count(),0);
    assert.deepEqual(errors,[]);
    console.log('Chromium',browser.version(),checks,'responsive panel checks, keyboard, local storage, text escaping, ACL menu and CSV passed');
  } finally { await browser.close(); }
})().catch(e=>{console.error(e);process.exitCode=1;});
