'use strict';
'require view';
'require rpc';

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
function etiquette(valeur) {return document.createTextNode(String(valeur));}
function tableau(s,ui) {
  return E('div',{style:'display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,280px),1fr));gap:1rem'},fiche(s,ui).map(function(g) {
    return E('section',{'class':'cbi-section'},[
      E('h3',{},[etiquette(g[0])]),
      E('table',{'class':'table'},g[1].map(function(r) {
        return E('tr',{'class':'tr'},[E('th',{'class':'th',style:'text-align:left'},[etiquette(r[0])]),
          E('td',{'class':'td',style:'overflow-wrap:anywhere'},[etiquette(r[1])])]);
      }))
    ]);
  }));
}
return view.extend({
  render:function() {
    var ui=ultraLang(document.documentElement && document.documentElement.lang), t=ui.t;
    var lang=E('select',{'class':'cbi-input-select','aria-label':'Langue / Language'},[
      E('option',{value:'fr',lang:'fr'},['Français']), E('option',{value:'en',lang:'en'},['English'])
    ]);
    lang.value=ui.code;
    var title=E('h2'), help=E('p'), panel=E('div'), info=E('p',{role:'status'});
    var button=E('button',{type:'button','class':'cbi-button cbi-button-action'});
    var page=E('div',{},[title,help,button,lang,info,panel]);
    var snapshot=null, lastRead=null;
    function paint() {
      page.lang=ui.code;
      title.textContent=t('UltraWRT · Réseau mobile','UltraWRT · Mobile network');
      help.textContent=t('Consultation locale. Un tiret indique une mesure indisponible. Les bandes peuvent être estimées par le modem.',
        'Local read-only view. A dash means no reading is available. The modem may estimate the bands.');
      button.textContent=t('Actualiser','Refresh');
      panel.textContent='';
      if (button.disabled) info.textContent=t('Lecture du modem…','Reading modem…');
      else if (!snapshot) info.textContent=t('Lecture indisponible. Vérifiez le service cellulaire et les droits de consultation.',
        'Reading unavailable. Check the cellular service and read permissions.');
      else {
        panel.appendChild(tableau(snapshot,ui));
        info.textContent=t('Dernière lecture à ','Last read at ')+lastRead.toLocaleTimeString(ui.locale);
      }
    }
    function actualiser() {
      if (button.disabled) return;
      button.disabled=true;
      snapshot=null;
      paint();
      return Promise.resolve().then(function(){return statusMobile();}).then(function(s) {
        if (!s || !s.modem || !s.network || !s.wan || s.error) return;
        snapshot=s;
        lastRead=new Date();
      }).catch(function(){snapshot=null;})
        .finally(function(){button.disabled=false;paint();});
    }
    lang.addEventListener('change',function(){ui.set(lang.value);paint();});
    button.addEventListener('click',actualiser);
    actualiser();
    return page;
  },
  handleSaveApply:null,handleSave:null,handleReset:null
});
