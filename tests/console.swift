import AppKit
import WebKit
let app = NSApplication.shared
let config=WKWebViewConfiguration()
config.websiteDataStore = .nonPersistent()
let width=Int(CommandLine.arguments[1])!
let web=WKWebView(frame:NSRect(x:0,y:0,width:width,height:1100),configuration:config)
let markup=try String(contentsOfFile:CommandLine.arguments[2],encoding:.utf8)
class Runner:NSObject,WKNavigationDelegate {
 func webView(_ browser:WKWebView,didFinish navigation:WKNavigation!){
 let test="""
 (()=>{
 const assert=(c,m)=>{if(!c)throw Error(m)};
 let widths=[];
 const v={"heure": 1797287801392, "surveillance": false, "disques": 1, "total": 1074432, "disponible": 985912, "duree": 20, "reception": 13166, "emission": 22636, "lien": 1, "charge": 0.22};
 if(!capture) afficher(v);
 for(const item of menu){item.click();widths.push(document.documentElement.scrollWidth);assert($('titre').textContent===item.textContent,'navigation');assert($('vue').innerText.length>60,'vide')}
 assert(widths.every(x=>x<=window.innerWidth),'largeur');
 $('language').value='en';$('language').onchange();
 assert($('titre').textContent==='Security'&&$('vue').innerText.includes('Read-only'),'English');
 $('language').value='fr';$('language').onchange();assert($('titre').textContent==='Protections','retour');
 menu[0].click();afficher(null);assert($('vue').innerText.length===0&&!$('avertir').hidden,'coupure');
 afficher(v);assert($('vue').innerText.includes('OpenWrt'),'retour');
 assert(performance.getEntriesByType('resource').length===0,'chargement externe');
 return JSON.stringify({widths,requests:performance.getEntriesByType('resource').length,ok:true});
 })()
 """
 browser.evaluateJavaScript(test){val,err in
  print(val ?? "ECHEC",err as Any); if err != nil || val == nil {exit(2)}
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
