'use strict';
const fs=require('fs'),path=require('path'),assert=require('assert').strict;
const root=path.join(__dirname,'racine');
function read(p){return fs.readFileSync(path.join(root,p),'utf8');}
const code=read('www/luci-static/resources/view/telstra/cellular.js');
const acl=JSON.parse(read('usr/share/rpcd/acl.d/luci-app-telstra-cell.json'));
assert.deepEqual(acl['luci-app-telstra-cell'].read,{ubus:{'telstra-cell':['status']}});
assert(!acl['luci-app-telstra-cell'].write);
let calls=0,answer;
const rpc={declare(spec){assert.deepEqual(spec,{object:'telstra-cell',method:'status'});return ()=>{calls++;if(answer instanceof Error)throw answer;return answer;};}};
function E(name,attrs,items=[]){
 const a={name,attrs,items,appendChild(v){this.items.push(v);},set textContent(s){this.items=[s];},addEventListener(t,f){this[t]=f;}};
 return a;
}
const prefs=new Map();
const storage={getItem:k=>prefs.get(k),setItem:(k,v)=>prefs.set(k,v)};
const view=Function('view','rpc','E','document','localStorage',code)(
  {extend:x=>x},rpc,E,{documentElement:{lang:'fr'},createTextNode:s=>({text:s})},storage);
const text=o=>typeof o==='string'?o:o.text!==undefined?o.text:o.items.map(text).join(' ');
(async()=>{
 assert.equal(view.handleSaveApply,null);assert.equal(view.handleReset,null);assert.equal(view.handleSave,null);
 answer={modem:{sim:'NOT INSERTED'},network:{},wan:{up:false},nr:null};
 const page=view.render(),btn=page.items[2];await new Promise(resolve=>setImmediate(resolve));
 assert(text(page).includes('Absente'));assert(text(page).includes('Déconnectées'));assert(!text(page).includes('null'));
 const selector=page.items[3];
 selector.value='en';selector.change();
 assert(text(page).includes('Not inserted'));assert(text(page).includes('Disconnected'));
 assert.equal(prefs.get('ultrawrt.language'),'en');assert.equal(calls,1);
 answer={modem:{sim:'READY'},network:{operator:'<b>Test</b>',tech:'5G'},nr:{sinr:0,band:'n78'},wan:{up:true,rx_bytes:0}};
 await btn.click();assert(text(page).includes('n78'));assert(text(page).includes('0 dB'));assert(text(page).includes('0 MiB'));
 selector.value='fr';selector.change();
 assert(text(page).includes('0 Mio'));assert.equal(calls,2);
 assert(text(page).includes('<b>Test</b>'));assert(!text(page).includes('Absente'));
 answer=new Error();await btn.click();assert(text(page).includes('Lecture indisponible'));assert(!text(page).includes('n78'));assert(!btn.disabled);
 selector.value='en';selector.change();assert(text(page).includes('Reading unavailable'));
 selector.value='fr';selector.change();
 answer={};await btn.click();assert(text(page).includes('Lecture indisponible'));
 assert.equal(calls,4);console.log('OK · ACL, 4 lectures simulées, aucun enregistrement');
})().catch(e=>{console.error(e);process.exitCode=1;});
