import AppKit
import WebKit
let app = NSApplication.shared
let config=WKWebViewConfiguration()
config.websiteDataStore = .nonPersistent()
let width=Int(CommandLine.arguments[1])!
let web=WKWebView(frame:NSRect(x:0,y:0,width:width,height:1100),configuration:config)
let markup=try String(contentsOfFile:"Atelier.html",encoding:.utf8)
class Runner:NSObject,WKNavigationDelegate {
 func webView(_ browser:WKWebView,didFinish navigation:WKNavigation!){
 let test="""
 (()=>{
 const assert=(c,m)=>{if(!c)throw Error(m)};
 const lang=code=>{$('language').value=code;$('language').onchange()};
 lang('fr');
 let widths=[];
 for(const id of ['home','options','mobile','stock']){
 document.querySelector('nav [data-to="'+id+'"]').click();
 assert(!$(id).hidden,id);widths.push(document.documentElement.scrollWidth);
 }
 $('filter').value='tailscale';stock();assert($('results').children.length>=1,'recherche');
 $('filter').value='';stock();assert($('results').children.length===864,'stock');
 go('options');assert($('choices').children.length===14,'options');
 const old=profile();$('all').click();assert(profile().options.length===14,'tout');
 readProfile(JSON.parse(JSON.stringify(old)));assert(profile().options.length===7,'import');
 try{readProfile({...old,activation:['sms']});throw Error('accepted');}catch(e){if(e.message==='accepted')throw e;}
 $('q').value='reseau';draw();assert($('choices').children.length>0,'filtre');
 $('reset').click();go('mobile');
 for(const val of ['real','lte','nr']){
 $('demo').value=val;radio();assert($('cards').innerText.includes('n78')===(val==='nr'),'5g');
 }
 const saved=JSON.stringify(profile());
 lang('en');
 assert(document.documentElement.lang==='en'&&$('cards').innerText.includes('Connected'),'English');
 assert($('demo').value==='nr'&&$('cards').innerText.includes('n78'),'simulation');
 go('options');assert($('q').placeholder==='Search features','search label');
 $('q').value='guest';draw();assert($('choices').innerText.includes('guest network'),'search');
 assert(JSON.stringify(profile())===saved,'profile');
 lang('fr');assert($('q').placeholder==='Rechercher une option','retour');
 $('q').value='';draw();$('demo').value='real';radio();go('home');
 return JSON.stringify({widths,requests:performance.getEntriesByType('resource').length,ok:true});
 })()
 """
 browser.evaluateJavaScript(test){val,err in
  guard err == nil, let value = val else { print("Échec", err as Any); exit(2) }
  print(value)
  let settings=WKSnapshotConfiguration()
  settings.snapshotWidth=NSNumber(value:width>600 ? 780:360)
  browser.takeSnapshot(with:settings){image,error in
   if let img=image,let data=img.tiffRepresentation,let rep=NSBitmapImageRep(data:data),let result=rep.representation(using:.png,properties:[:]){
    try? result.write(to:URL(fileURLWithPath:"preview-\(width).png"))
   }
   exit(0)
  }
 }
 }
}
let runner=Runner()
web.navigationDelegate=runner
web.loadHTMLString(markup,baseURL:nil)
DispatchQueue.main.asyncAfter(deadline:.now()+10){exit(1)}
app.run()
