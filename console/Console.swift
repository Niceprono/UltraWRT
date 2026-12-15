import AppKit
import WebKit
let app=NSApplication.shared
let verif=ProcessInfo.processInfo.environment["UW_VERIF"]=="1"
let conf=WKWebViewConfiguration()
conf.websiteDataStore = .nonPersistent()
let w=NSWindow(contentRect:NSRect(x:0,y:0,width:1020,height:800),styleMask:[.titled,.closable,.resizable,.miniaturizable],backing:.buffered,defer:false)
let web=WKWebView(frame:w.contentView!.bounds,configuration:conf)
class Lecture:NSObject,WKNavigationDelegate,NSWindowDelegate {
 var charge=false
 func webView(_ view:WKWebView,decidePolicyFor action:WKNavigationAction,decisionHandler:@escaping(WKNavigationActionPolicy)->Void){
  decisionHandler(!charge && action.request.url?.scheme=="about" ? .allow:.cancel)
 }
 func windowWillClose(_ notification:Notification){exit(0)}
 func webView(_ view:WKWebView,didFinish navigation:WKNavigation!){
  charge=true
  DispatchQueue.global().async {
   while let ligne=readLine() {
    guard let data=ligne.data(using:.utf8),let m=(try? JSONSerialization.jsonObject(with:data)) as? [String:NSNumber],let json=try? JSONSerialization.data(withJSONObject:m),let val=String(data:json,encoding:.utf8) else{exit(2)}
    DispatchQueue.main.async {web.evaluateJavaScript("afficher("+val+"); document.getElementById('vue').children.length > 0"){result,e in
     if e != nil || result as? Bool != true {exit(3)}
     if verif {print("Rendu natif validé")}
    }}
   }
   DispatchQueue.main.async{app.terminate(nil)}
  }
 }
}
guard let entree=readLine(),let data=Data(base64Encoded:entree),let page=String(data:data,encoding:.utf8) else{exit(1)}
let lecture=Lecture()
app.setActivationPolicy(.regular)
w.title="UltraWRT · Console"
w.contentView=web
w.minSize=NSSize(width:385,height:450)
w.delegate=lecture
web.navigationDelegate=lecture
w.center()
if !verif {w.makeKeyAndOrderFront(nil)
app.activate(ignoringOtherApps:true)}
web.loadHTMLString(page,baseURL:nil)
app.run()
